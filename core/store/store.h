/* store.h - the Store itself: its state and what can be asked of it */
#pragma once
#include "util/util.h"

#ifndef ST_VERSION                 /* the build passes both, read from app.conf (see build.py) */
#define ST_VERSION "0.1.0"
#define ST_VERSION_CODE 100
#endif
#define ST_SVC_EXE "SPAppstoreService.exe"   /* this program's name in the app folder */
#define ST_PORT 47110              /* loopback only: the QML view talks to the service here */
#define ST_STORE_ID 0x000000C1u    /* the Store's own PackageID (see app.conf) */
#define ST_FIRST_OWN_ID 0x50u        /* those below are left to the factory apps: 0x02 to 0x42 are known, see docs/the-unit.md */
#define ST_MAX_REPOS 64
#define ST_MAX_APPS 256
#define ST_MAX_INSTALLED 128
#define ST_MAX_OLD 160             /* older versions, of all apps together */
#define ST_MAX_OLD_EACH 12         /* and of one app */
#define ST_REPO_SELF 0xFFFFFFFFu   /* "repo" of the Store's own older versions, from its update source */
#define ST_PAGE_PATH 120           /* where a page, or a picture in it, is in its repository */
#define ST_INDEX_MAX (512u * 1024u)        /* largest repository index accepted */
#define ST_PKG_MAX (400u * 1024u * 1024u)  /* largest package accepted */

/* ---- store logic ---------------------------------------------- */
typedef struct {
  char url[300];
  char name[80];
  char error[160];
  u32 apps;
  int loaded;
  char branches[1500];        /* GitHub: the branches it has, one per line, the default one first (branches.c) */
  char default_branch[104];
  int no_branches;            /* they could not be read the last time */
  int picked;                 /* the user chose the branch: do not look on another one */
  char etag[100];             /* what the server called the index that its apps here are from; "" = read it whole */
  u32 branches_day;           /* when the branches were read */
  int off;                    /* switched off: stays in the list, but is not read and offers no apps */
} st_repo;
typedef struct {
  u32 repo;                   /* index into the repo table */
  u32 id;
  char name[64], version[24], summary[200], author[48], url[300], sha256[65];
  u32 version_code, size;
  char icon[300];             /* the picture the index names, or "" */
  int has_icon;               /* a picture of it is there (icons.c) */
  int folder; u32 folder_at;  /* is there a folder with its ID: 1 yes, 2 no, 0 not looked yet; and when that was (state.c) */
  char page[ST_PAGE_PATH], changes[ST_PAGE_PATH];      /* the Markdown files the index names, from there; or "" (page.c) */
  u32 ihu;                    /* IHU_* bits of the unit versions it is made for; IHU_ALL when the index names none */
  int lost_looked; char lost[32];     /* what lies unrecorded in its folder: 1 this app, in version "lost"; 2 something else; 0 not looked yet */
} st_app;
#define IHU_30 1u
#define IHU_31 2u
#define IHU_32 4u
#define IHU_ALL 7u
typedef struct {
  u32 id;
  char name[64], version[24], repo[300];
  u32 version_code;
  /* not saved, but looked up when first needed: */
  int icon;                   /* its folder has a picture: 1 yes, 2 no, 0 not looked yet */
  int tile_looked; char tile[64], view[64];      /* the name on its tile, and its screen program */
  int used;                   /* it is open right now (inuse.c) */
  int prev_looked; u32 prev_code; char prev[24]; /* the version before it, if that is kept (previous.c): 1 yes, 2 no */
} st_inst;
/* their names are in jobs.c */
enum { JOB_NONE, JOB_REFRESH, JOB_INSTALL, JOB_UNINSTALL, JOB_UPDATE /* queue.c */, JOB_SELFUPDATE, JOB_LEAVE, JOB_RESET, JOB_TEST /* background.c */, JOB_KINDS };
enum { PH_NONE, PH_STARTING, PH_DOWNLOADING, PH_READING, PH_VERIFYING, PH_KEEPING, PH_UNPACKING, PH_PROGRAMS, PH_INSTALLING, PH_HANDOVER, PH_REMOVING, PH_OWN_UPDATE, PH_BRANCHES, PH_ALLOWING, PH_DONE, PH_FAILED, PHASE_COUNT };
typedef struct {
  int kind;                   /* JOB_... */
  int phase;                  /* PH_... */
  char app[64];
  char error[200];
  u32 done, total;            /* bytes for the current phase */
  int running;
  int live;                   /* the unit took the app over at once: no restart needed */
} st_job;

enum { ASK_ADD, ASK_INSTALL, ASK_UNINSTALL, ASKS };

typedef struct {
  char app_dir[200], data_dir[200];   /* the Store's own folders */
  char qt_root[64], icon_root[64];    /* \HDD3\Qt and \SD\Qt on the unit */
  st_repo repos[ST_MAX_REPOS]; u32 nrepos;
  st_app apps[ST_MAX_APPS]; u32 napps;
  st_app old[ST_MAX_OLD]; u32 nold;   /* what the repositories list as "versions": older ones that can be gone back to */
  st_inst inst[ST_MAX_INSTALLED]; u32 ninst;
  st_job job;
  u32 ihu;                            /* what this unit can be (IHU_* bits); 0 = not known */
  u32 ihu_can;                        /* the same from the hardware alone; the user's choice counts only where this leaves two open */
  int ihu_any;                        /* the user lets apps for other versions in */
  int unasked[ASKS];                  /* what is done without the question first (asks.c) */
  int auto_add;                       /* what Discover finds goes into the list by itself (autoadd.c) */
  int details;                        /* the state also says what only few want to know of each app (asks.c) */
  int mood_off;                       /* the screen keeps its usual colours (asks.c) */
  u32 view;                           /* how the screen lists the apps (asks.c) */
  u32 log_days;                       /* after how many days old logs are deleted (logs.c); 0 = never */
  char board[48];                     /* the board revision the unit reports, for people to read */
  int restart_needed;
  int roots;                          /* trusted TLS roots loaded */
  /* updating the Store itself (update.c) */
  char update_url[300];               /* the one repository Store updates are taken from; "" = none */
  char update_error[160];             /* why the last look for an update failed */
  st_app update;                      /* the newer Store found there; id 0 = none */
  u32 update_newest;                  /* the number of the newest one listed there, newer or not; 0 = not known */
  char channel[64];                   /* the beta updates come from (channel.c); "" = the full releases */
  char channels[2048];                /* the betas there are, one to a line */
  int update_pending;                 /* an update is in place except for files that are in use */
  int updated;                        /* this start is the first one of a newer version */
  int update_finish;                  /* it went in the old way: the unit is asked to take it over (selfupdate.c) */
  int unit_started;                   /* the unit started this service, and can close it */
  int back;                           /* this is the kept service of the version before, started because the new one does not run (previous.c) */
  int quit, relaunch;                 /* end the API loop; then start the service again */
  int any_cpu;                        /* tests only: programs are not checked */
  int quick;                          /* tests only: updates in the background wait seconds, not minutes */
  int slow;                           /* PC preview only: take time over each step so the progress can be watched */
} st_state;
extern st_state g_st;

void store_init(void);
int store_repo_add(const char *url, u32 instead, char *err, u32 errcap);     /* instead: it takes the place of this one, and is off if that was; ST_REPO_SELF: it is one more */
int store_repo_remove(u32 idx);
const char *store_repo_switch(u32 idx, int on);                /* on or off; 0, or why not */
const char *store_repo_branch(u32 idx, const char *branch);     /* look at another branch; 0, or why not */
const char *store_set_ihu(const char *version);       /* the user says which one it is; 0, or why not */
void discover_apps_json(st_buf *b, const char *full);  /* the apps of one that was found */
const char *ask_set(const char *what, int on);        /* ask before "add" (a repository from Discover) or "install" (an app), or not; 0, or why not */
const char *language_set(const char *id);              /* of the screen, "": the unit's; 0, or why not. One that is not here is downloaded first */
const char *language_get(const char *id, int choose);  /* downloads one; choose: and it is the language of the screen then */
const char *language_look(int again);                  /* reads the list of those that can be downloaded, in the background */
const char *language_cancel(void);                     /* the download that runs is not wanted any more */
const char *language_no(void);                         /* the language of the unit is not offered any more */
void language_wake(void);                              /* the screen is there: a chosen language that did not come is tried again */
void language_shown(const char *id);                   /* which language the screen found for Automatic */
void *language_file(const char *id, u32 *n);          /* what it is made of, to be freed; 0: there is none */
const char *store_details(int on);                    /* more about each app in the state, or not; 0, or why not */
const char *store_mood(int on);                       /* the colour of the car's mood light for the screen, or not */
const char *store_view(const char *name);             /* how the screen lists the apps: list, names or pictures; 0, or why not */
const char *store_view_name(void);
const char *store_ihu_any(int on);                    /* switches the check of apps' IHU versions off or on */
int store_start_refresh(int all);     /* all: also what hardly changes, the branches and the betas, if it was read today */
const char *store_cache_clear(void);  /* 0, or why not (cache.c) */
int store_start_install(u32 repo, u32 id, u32 version, int replace);     /* version: the number of an older one; 0 = the one listed.
                                         replace: also in the place of another app with its ID */
const char *queue_add(const char *list, int own);      /* own: begun by background.c; "repo:id,repo:id": installs or updates them one by one; 0, or why not (queue.c) */
int job_cancel(void);                 /* the user does not want what is being downloaded; 0: too late for that, or nothing is (jobs.c) */
const char *queue_cancel(u32 id);     /* not this one, if it is not downloaded yet; 0, or why not */
void queue_stop(void);                /* not those that still wait */
const char *leave_start(void);        /* removes the Store itself; 0, or why not (leave.c) */
const char *reset_start(void);        /* the same, but first all apps that it installed */
int store_start_uninstall(u32 id);    /* also while a refresh runs, which then goes on unseen */
void store_finish_update(void);       /* at the start of the service: see selfupdate.c */
const char *store_channel_set(const char *name);       /* updates from a beta, or "": from the full releases; 0, or why not */
int store_start_selfupdate(u32 version);   /* download the newer Store, or the older one with this number, and hand over to it */
st_inst *store_installed(u32 id);     /* the record of an app the Store installed, or 0 */
st_inst *store_conflict(const st_app *a, const char *repo_url);     /* the installed app that has its ID and is another one, or 0 */
void store_state_json(st_buf *b);
const char *store_proxy_set(int on, const char *host, const char *port);
void telemetry_url(const char *url);                  /* tests: where the report goes, or "preview" */
void telemetry_wanted(void);                          /* the next refresh is the screen's: after it the report may go out (telemetry.c) */
const char *telemetry_look(void);                     /* puts the report together, to be shown; 0, or why not */
const char *telemetry_again(void);                    /* the user shares it again, with another version than before; 0, or why not */
const char *telemetry_asked(void);                    /* the question is on the screen: it does not come again, and is a no until there is an answer */
const char *telemetry_set(int on);                    /* the user agrees to it, or not; 0, or why not */
void logs_tick(void);                                 /* deletes the old ones when a new day begins */
const char *logs_keep(u32 days);                      /* 0, or why not */
int store_save_logs(char *said, u32 cap);             /* to a USB stick (logs.c); 0: saved, and "said" says where */
u32 store_manifest_version(const char *path);         /* ApplicationVersion of a ManifestFile.ini; 0 = none */

/* ---- the app that starts with the car (autostart.c) ---------------------- */
void autostart_load(void);
void autostart_tick(void);
u32 autostart_id(void);                               /* 0 = none */
const char *autostart_set(u32 id);
int boot_sync(void);                                  /* the unit starts the service by itself only while an app is chosen */

/* ---- updates without the screen (background.c) ---------------------------- */
int background_first(void);                           /* the first thing a service does: did the last start end in a crash? */
void background_load(void);
void background_tick(void);
void background_end(void);                            /* the service ends as it should */
void background_restart(void);                        /* the unit is about to be restarted, as somebody wants */
const char *background_set(int on);                   /* on: begins with the test run; 0, or why not */
void background_seen(void);                           /* the user has read why it was switched off */
const char *background_stick(void);                   /* the recovery stick is plugged in: what it is called, or 0 */

/* ---- pictures of the apps (icons.c) ---------------------------------------- */
#define ST_ICON_MAX (1024u * 1024u)
void icons_known(st_app *list, u32 n);                /* sets has_icon */
void icons_start(void);                               /* fetches the missing ones, in the background */
void icon_json(st_buf *b, const st_app *a, st_inst *s);
u8 *icon_bytes(u32 repo, u32 id, u32 *n);

/* ---- the page of an app (page.c) ------------------------------------------- */
const char *page_open(u32 repo, u32 id);              /* reads what its author wrote, in the background; 0, or why not */
void page_json(st_buf *b, u32 rev);
const u8 *page_picture(u32 n, u32 crc, u8 **all, u32 *size, const char **type);

/* ---- from a USB stick (usb.c) ----------------------------------------------- */
#define USB_AGAIN 0
#define USB_OPEN 1
#define USB_UP 2
const char *usb_look(int how, u32 look, u32 k);       /* reads the folder shown, or goes to another, in the background; these two: 0, or why not */
const char *usb_install(u32 look, u32 k, int replace);           /* file k of the list with this number */
u8 *usb_icon(u32 look, u32 k, u32 *n);

/* ---- the unit's notifications (notify.c) -------------------------------------- */
const char *notify_set(const char *what, int on);     /* "all", "updating", "ready", "apps" or "repos"; 0, or why not */
const char *notify_duration(u32 step);                /* how long one stays: 0 (short) to 3 (extra long). Shows one, to try it */
void notify_settle(void);                             /* before this service or the unit is ended: that is no crash */
void notify_go_on(void);                              /* it was not ended after all */
int notify_search(void);                              /* lets Discover search if it has not done so today and that is wanted; 1: it does */

/* ---- repositories others have published (discover.c) -------------------------- */
const char *auto_set(int on);                         /* adds what is found to the list by itself, or not (autoadd.c); 0, or why not */
void auto_look(void);                                 /* the screen reads the repositories: looks for new ones too, if that is on */
const char *discover_look(int again);                 /* searches in the background; again: also if that was a short while ago. 0, or why not */

/* ---- going back to the version before (previous.c) -------------------------- */
const char *previous_start(u32 id);                   /* 0, or why not */
int previous_get(u32 id, st_app *a, char *repo, u32 cap);
void trial_load(void);
void trial_shown(void);
void trial_tick(void);

/* ---- installing through the unit's app manager (arbiter.c) --------------- */
#define ARB_DONE 0                                    /* installed and registered, no restart needed */
#define ARB_REFUSED 1                                 /* nothing was changed */
#define ARB_STUCK 2                                   /* started, and no end seen */
int arbiter_install(u32 id, const char *zip, u32 version);
/* ---- which apps are open (inuse.c) ------------------------------------------ */
extern const char IN_USE[];                           /* why such an app is not removed */
void in_use_often(void);                              /* looks if it was a while ago; not with the lock held */
int in_use(u32 id);                                   /* looks now; not with the lock held */

int arbiter_remove(u32 id);                           /* ARB_DONE: removed and out of the menu */
int arbiter_install_self(const char *staged, u32 version);
void arbiter_restore(void);

/* ---- updating the Store itself (update.c) -------------------------------- */
int update_on_start(void);            /* puts a staged update into place; 1 = this process must end */
void update_tick(void);               /* tries again for files that were in use */
void update_installer(void);          /* what the staged service program does when started as the installer */
void update_relaunch(void);           /* starts the installed service program again */
void update_no_rename(int on);        /* test switch */

/* ---- local API for the screen (api.c) ----------------------------------------- */
int api_serve(u16 port);              /* runs until g_st.quit is set */
