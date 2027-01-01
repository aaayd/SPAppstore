/* shell.cpp - the view's dealings with the unit's HMI: where on the screen the app may draw, and when.
 *
 * It answers the HMI's widget-state messages through IVIExtension.dll, as every tile app must (the
 * sequence follows sls13n's sensus-sdk, whose HelloWorld was tested on a unit).
 *
 * Built with ihu/toolchain.py and no Qt headers, so the object that receives Qt signals has its
 * meta-object written out by hand below (what moc would generate for a class with six slots). */
#include "view.h"

/* ---- meta-object of StoreShell ------------------------------------------------ */

static const struct {
  QByteArrayData data[8];
  char chars[60];
} shell_strings = {
  { /* offset = where the text starts, counted from its own entry */
    { -1, 10, 0, 8 * 16 - 0 * 16 + 0 },      /* 0 "StoreShell" */
    { -1, 6, 0, 8 * 16 - 1 * 16 + 11 },      /* 1 "onWill" */
    { -1, 0, 0, 8 * 16 - 2 * 16 + 18 },      /* 2 "" */
    { -1, 5, 0, 8 * 16 - 3 * 16 + 19 },      /* 3 "onDid" */
    { -1, 7, 0, 8 * 16 - 4 * 16 + 25 },      /* 4 "onFrame" */
    { -1, 6, 0, 8 * 16 - 5 * 16 + 33 },      /* 5 "onFull" */
    { -1, 9, 0, 8 * 16 - 6 * 16 + 40 },      /* 6 "onGesture" */
    { -1, 8, 0, 8 * 16 - 7 * 16 + 50 },      /* 7 "onSwitch" */
  },
  "StoreShell\0onWill\0\0onDid\0onFrame\0onFull\0onGesture\0onSwitch\0"
};

static const unsigned shell_data[] = {
  7,        /* revision */
  0,        /* class name */
  0, 0,     /* class info */
  6, 14,    /* methods: count, offset */
  0, 0,     /* properties */
  0, 0,     /* enums */
  0, 0,     /* constructors */
  0,        /* flags */
  0,        /* signal count */
  /* slots: name, argc, parameters, tag, flags (public slot) */
  1, 0, 44, 2, 0x0a,
  3, 0, 45, 2, 0x0a,
  4, 0, 46, 2, 0x0a,
  5, 0, 47, 2, 0x0a,
  6, 0, 48, 2, 0x0a,
  7, 0, 49, 2, 0x0a,
  /* parameters: return type only (QMetaType::Void) */
  43, 43, 43, 43, 43, 43,
  0
};

class StoreShell;
static void shell_static_metacall(QObject *o, QMetaObject::Call c, int id, void **a);
static QMetaObject shell_meta = { { 0 /* QObject's, set at start */, &shell_strings, shell_data, shell_static_metacall, 0, 0 } };

/* ---- the collapsed tile ----------------------------------------------------------- */

/* What the home screen shows while the app's tile is collapsed, or another app is in it, is what the app itself
 * registers: a name and a picture (QIVIBuiltInSystemUI::registerAppDescriptions). The manifest's icons are for the
 * menu. The unit draws the last description over the open app too, so there it has to be empty. (As in sls13n's
 * sensus-capture, MIT licence, whose tile shows both on a car.)
 * The three strings are passed as addresses, and the function called destroys them. Each text has room for 63 bytes. */
typedef void (*register_fn)(void *ui, void *name, void *spoken, void *picture, int slider, unsigned, unsigned, unsigned, int);
static register_fn register_app;
static wchar_t tile_picture[320];

static void put_text(void *at, const wchar_t *s) { new (at) QString(QString::fromWCharArray((const ushort_t *)s, (int)ihu_wcslen(s))); }

static void describe(QIVIBuiltInSystemUI *ui, bool collapsed)
{
  void *text[3];
  if (!register_app) return;
  put_text(&text[0], collapsed ? L"Homebrew" : L"");
  put_text(&text[1], L"");
  put_text(&text[2], collapsed ? tile_picture : L"");
  register_app(ui, &text[0], &text[1], &text[2], 0, 0, 0, 0, 0);
  ihu_log(L"[store] tile: %s", collapsed ? L"name and picture given" : L"cleared, the app is open");
}

/* ---- the handshake --------------------------------------------------------------- */

bool g_shown;

class StoreShell : public QObject {
public:
  QQuickView *const view;

  StoreShell(QQuickView *v, QIVIBuiltInSystemUI *ui)
    : QObject(0), view(v), sysui(ui), timer(0), ticks(0), light(-1), slow(false), changing(false), allowed(false), loaded(false), frames(0), blank(0), described(0), last() {}

  const QMetaObject *metaObject() const override { return &shell_meta; }
  void *qt_metacast(const char *name) override
  {
    const char *mine = "StoreShell";
    int i = 0;
    while (name && name[i] && name[i] == mine[i]) i++;
    if (name && name[i] == 0 && mine[i] == 0) return this;
    return QObject::qt_metacast(name);
  }
  int qt_metacall(QMetaObject::Call c, int id, void **a) override
  {
    id = QObject::qt_metacall(c, id, a);
    if (id < 0) return id;
    if (c == QMetaObject::InvokeMetaMethod) {
      if (id < 6) shell_static_metacall(this, c, id, a);
      id -= 6;
    }
    return id;
  }

  /* The HMI is about to change this app's place, or the user has begun to swipe to another pane: say "go
   * ahead" and stay on the screen, as Volvo's own apps do. Hidden here, the pane would be black until the
   * finger is lifted. onDid says how it ended. */
  void onWill()
  {
    ihu_log(L"[store] notifyWillSetWidgetState");
    changing = true;
    described = 0;                                     /* given anew after every change, as the unit may have shown another app */
    watch();
    sysui->reportWillSetWidgetStateCompleted(QIVIBuiltInSystemUI::PausingResultNoCapture);
  }

  /* the change is done: take the new place and report at once */
  void onDid()
  {
    ihu_log(L"[store] notifyDidSetWidgetState");
    changing = false;
    lookAtLight();                                     /* it may be another one since the app was last seen */
    applyLayout();
    sysui->reportDidSetWidgetStateCompleted(QIVIBuiltInSystemUI::DrawingResultFirstDrawCompleted);
    watch();
  }

  void onFrame()
  {
    if (!frames++) ihu_log(L"[store] first frame drawn");
  }

  void onFull()
  {
    ihu_log(L"[store] full screen asked for");
    if (sysui) sysui->requestFullScreenView();
  }

  /* the QML is there: show the window if the unit already gave the app its place */
  void start()
  {
    loaded = true;
    memset(&last, 0, sizeof last);                   /* this QML was not told its place yet */
    QObject *root = reinterpret_cast<QObject *>(view->rootObject());
    if (root) root->setProperty("plain", QVariant((int)mood_off()));
    light = -1;
    lookAtLight();
    if (!sysui) { render(true); return; }              /* no way to ask the unit: just show it */
    applyLayout();
    watch();
  }

  void lookAtLight()
  {
    QObject *root = reinterpret_cast<QObject *>(view->rootObject());
    int now = mood_light();
    if (now == light || !root) return;
    light = now;
    root->setProperty("light", QVariant(now));
  }

  /* The window covers the whole screen and stays there; the app moves inside it (qml/main.qml). */
  void applyLayout()
  {
    SystemUI_LayoutInfo l = sysui->getWidgetAttribute();
    int now = l.layoutState == 2 ? 1 : 2;
    if (described != now) { described = now; describe(sysui, now == 1); }
    if (changing && l.layoutState != 3 && l.layoutState != 4) return;      /* on its way out: as it is until onDid */
    if (l.x != last.x || l.y != last.y || l.width != last.width || l.height != last.height || l.secondaryY != last.secondaryY || l.layoutState != last.layoutState) {
      last = l;
      ihu_log(L"[store] layout x=%d y=%d w=%d h=%d touch=%d,%d state=%u", l.x, l.y, l.width, l.height, l.secondaryX, l.secondaryY, l.layoutState);
      QObject *root = reinterpret_cast<QObject *>(view->rootObject());
      if (root) {
        if (l.width > 0 && l.height > 0) {
          root->setProperty("safeX", QVariant(l.x));
          root->setProperty("safeY", QVariant(l.y));
          root->setProperty("safeWidth", QVariant(l.width));
          root->setProperty("safeHeight", QVariant(l.height));
          root->setProperty("touchY", QVariant(l.secondaryY));
        }
        root->setProperty("layoutState", QVariant((int)l.layoutState));
      }
    }
    render(l.layoutState == 3 || l.layoutState == 4);    /* on the home screen, full screen */
  }

protected:
  /* right after a change the unit may not have settled the place yet: ask again for six seconds */
  void timerEvent(QTimerEvent *) override
  {
    lookAtLight();
    if (slow) return;
    applyLayout();                                       /* full screen is only asked for by the user: onFull */
    /* shown for two seconds and nothing drawn: the window is hidden and shown again, which up to 0.1.9 every
     * start did and which brought the first frame */
    if (allowed && !frames && ++blank % 8 == 0) {
      ihu_log(L"[store] no frame drawn yet: the window is shown again");
      view->window()->hide();
      view->window()->show();
      view->window()->requestActivate();
      if (blank < 40) ticks = 24;
    }
    if (--ticks <= 0 && timer) {
      killTimer(timer);
      slow = allowed;
      timer = slow ? startTimer(1000, Qt::CoarseTimer) : 0;
      ihu_log(L"[store] settled: state %u, %u frames drawn", last.layoutState, frames);
    }
  }

private:
  void watch()
  {
    ticks = 24;
    if (timer && slow) { killTimer(timer); timer = 0; }
    slow = false;
    if (!timer) timer = startTimer(250, Qt::CoarseTimer);
  }

  void render(bool on)
  {
    if (on == allowed || (on && !loaded)) return;
    allowed = g_shown = on;
    ihu_log(on ? L"[store] window shown" : L"[store] window hidden");
    if (!on) { view->window()->hide(); return; }
    view->window()->show();
    view->window()->requestActivate();
  }

  QIVIBuiltInSystemUI *sysui;
  int timer, ticks;
  int light;                                           /* the mood light as the QML knows it */
  bool slow;                                           /* the timer only looks at that */
  bool changing, allowed, loaded;
  unsigned frames, blank;
  int described;                                       /* the tile: 0 to be given, 1 name and picture, 2 empty */
  SystemUI_LayoutInfo last;
};

static void shell_static_metacall(QObject *o, QMetaObject::Call c, int id, void **a)
{
  StoreShell *s = static_cast<StoreShell *>(o);
  if (c != QMetaObject::InvokeMetaMethod) return;
  if (id == 0) s->onWill();
  else if (id == 1) s->onDid();
  else if (id == 2) s->onFrame();
  else if (id == 3) s->onFull();
  /* Only logged, to learn who gets a swipe over the app: whether the unit passes gestures on, and which. The
   * signal's own argument is in a[1], as the call comes straight from it. */
  else if (id == 4) ihu_log(L"[store] gesture on the tile: %d", a && a[1] ? *(int *)a[1] : -1);
  else if (id == 5) ihu_log(L"[store] gestures on the tile switched: %d", a && a[1] ? (int)*(unsigned char *)a[1] : -1);
}

static bool link_signal(QObject *sender, const char *signal, QObject *receiver, const char *slot, const wchar_t *what)
{
  /* "2" and "1" are what Qt's SIGNAL() and SLOT() macros put in front */
  QMetaObject::Connection c = QObject::connect(sender, signal, receiver, slot, Qt::AutoConnection);
  ihu_log(L"[store] connect %s: %s", what, c.d_ptr ? L"ok" : L"FAILED");
  return c.d_ptr != 0;
}

/* ---- IVIExtension.dll, loaded while running ------------------------------------------ */

struct LateImport { void **slot; const char *name; };
extern "C" LateImport late_IVIExtension[];                /* made by ihu/toolchain.py from qt.imports */

static HANDLE g_ivi;

static bool load_ivi()
{
  HANDLE m = LoadLibraryW(L"IVIExtension.dll");
  if (!m) { ihu_log(L"[store] IVIExtension.dll cannot be loaded, error %u", GetLastError()); return false; }
  for (LateImport *f = late_IVIExtension; f->slot; f++) {
    wchar_t w[200];
    int i = 0;
    for (; f->name[i] && i < 199; i++) w[i] = (wchar_t)f->name[i];
    w[i] = 0;
    *f->slot = GetProcAddressW(m, w);
    if (!*f->slot) { ihu_log(L"[store] IVIExtension.dll has no %s", w); return false; }
  }
  register_app = (register_fn)GetProcAddressW(m, L"?registerAppDescriptions@QIVIBuiltInSystemUI@@QAAXVQString@@00W4SliderType@1@III_N@Z");
  if (!register_app) ihu_log(L"[store] IVIExtension.dll cannot register a name for the tile");
  wsprintfW(tile_picture, L"%sapp\\tile_icon.png", g_base);
  ihu_log(L"[store] IVIExtension.dll loaded");
  g_ivi = m;
  return true;
}

/* ---- setting it up ------------------------------------------------------------------- */

StoreShell *shell_start(QQuickView *view)
{
  QIVIBuiltInSystemUI *sysui = load_ivi() ? new (ihu_alloc(1024)) QIVIBuiltInSystemUI() : 0;
  shell_meta.d.superdata = qobject_meta_import;
  StoreShell *shell = new (ihu_alloc(sizeof(StoreShell) + 64)) StoreShell(view, sysui);
  link_signal(view->object(), "2frameSwapped()", shell, "1onFrame()", L"frameSwapped");
  if (sysui) {
    notices_init(sysui, g_ivi);
    link_signal(sysui->object(), "2notifyWillSetWidgetState()", shell, "1onWill()", L"notifyWillSetWidgetState");
    link_signal(sysui->object(), "2notifyDidSetWidgetState()", shell, "1onDid()", L"notifyDidSetWidgetState");
    link_signal(sysui->object(), "2notifyImageOperationOnTile(GestureOperation)", shell, "1onGesture()", L"notifyImageOperationOnTile");
    link_signal(sysui->object(), "2notifySwitchImageOperationOnTile(bool)", shell, "1onSwitch()", L"notifySwitchImageOperationOnTile");
    SystemUI_StartUpInfo st = sysui->requestGetStartUpInformation();
    ihu_log(L"[store] start-up info: resume=%u category=%u audio=%u", st.isResume, st.appCategory, st.audioPriority);
    sysui->requestSwitchImageOperationOnTile(true);
  }
  return shell;
}

void shell_qml_loaded(StoreShell *shell)
{
  QObject *root = reinterpret_cast<QObject *>(shell->view->rootObject());
  if (root) link_signal(root, "2fullScreenAsked()", shell, "1onFull()", L"fullScreenAsked");
  else ihu_log(L"[store] the QML did not load");
  shell->start();
}
