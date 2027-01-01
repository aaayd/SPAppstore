/* internal.h - what the files of store/ share, and nobody else needs */
#pragma once
#include "store/store.h"

/* saved.c */
void data_path(char *out, u32 cap, const char *name);          /* a file in the Store's data folder */
const char *keep_choice(const char *name, const char *text);   /* what the user chose, as a file there; text 0: no such file, which is how it is as shipped. 0, or why not */
int kept_choice(const char *name);                             /* is there one */
void app_root(char *out, u32 cap, u32 id);
void icon_path(char *out, u32 cap, const char *kind, u32 id);  /* kind: "APPICON" or "OTAICON" */
void save_repos(void);
void save_installed(void);
const char *inst_view(st_inst *s);                             /* the program of its screen, from its manifest, or "" */
st_app *store_offer(const st_inst *s, int *own);               /* what the repositories have for an installed app, or 0; with the lock held. It follows the one it came
                                                                  from (own: 1), whatever others list; without that one the newest counts. As in Store.qml: together */
void own_icons(void);                                          /* the Store's own launcher icons, when missing or changed */

/* jobs.c: kind is one of JOB_..., phase one of PH_... (store.h) */
const char *job_kind_name(int kind);
const char *job_phase_name(int phase);
u32 job_begin(int kind, const char *app);              /* its number; 0: another job is running. A refresh gives way */
int job_start(int kind, void (*thread)(void *));       /* the same, and a thread that gets the number */
int job_busy(void);                                            /* is another job running than a refresh, which is stopped by this */
int job_other(void);                                           /* the same, and the refresh goes on */
int job_waits(void);                                           /* is any job running: what goes on beside them lets it go first */
int job_stopped(u32 job);                                      /* a refresh: something else took its place */
void job_phase(u32 job, int phase, u32 total);                 /* these four do nothing for a job no longer shown */
void job_app(u32 job, const char *app);
void job_done(u32 job, u32 bytes);
extern const char JOB_CANCELLED[];                             /* why a job came to nothing that the user has called off */
int job_cancelled(void);
int job_past(u32 job, int phase);                              /* job_phase, from which on it is too late; 0: it was called off before */
void job_next(const char *app);                                /* the same job goes on with another app; with the lock held */
int job_may_cancel(void);                                      /* with the lock held */
void job_end(u32 job, const char *error);                      /* 0: it went well */
void net_begin(void);                                          /* around all network use of a job */
void net_end(void);
int net_wanted(void);                                          /* somebody waits in net_begin */

/* install.c */
#define INSTALL_STUCK "The unit started to install the app and has not finished."
const char *install_listed(u32 job, u32 repo, u32 id, char *err, u32 errcap);     /* within a job: what a repository lists, but not in another app's place */

int install_back(void);                                        /* an app that was being replaced when the power went, or whose update failed. -1: not possible now */

/* queue.c */
void queue_json(st_buf *b);                                    /* with the lock held */

/* logs.c */
void language_load(void);
void language_json(st_buf *b);                                 /* with the lock held */
int language_first(void);                                      /* a language is being fetched: a refresh lets it go first, as a page */
void logs_load(void);
void logs_clear(void);                                         /* all in the folder the apps share, but for those that are open */

/* cache.c */
void cache_write(const char *name, const void *data, u32 n);
void repos_forget(void);                                       /* these three with the lock held: forgets what was read */
int discover_forget(void);                                     /* -1: it is being read right now */
void discover_load(void);

/* address.c */
void expand_repo(const char *in, char *out, u32 cap);          /* as typed -> the address of the index */
void repo_label(const char *url, char *out, u32 cap);          /* and back, as short as it can be typed */
int alt_url(const char *url, char *out, u32 cap);              /* where else to look; 0 when there is nowhere */
int safe_ref(const char *s);                                   /* can it be a branch in an address */
u32 github_name(const char *url, char *name, u32 cap);         /* "user/repo" of an index on GitHub, and where the branch begins in url; 0: not on GitHub */
typedef struct { u32 n, sum[ST_MAX_REPOS]; } repo_names;       /* which repositories of GitHub are in the list, on whichever branch: for looking up many */
void repo_names_of(repo_names *all);                           /* with the lock held */
int repo_named(const repo_names *all, const char *full);       /* is "user/repo" one of them */

/* branches.c */
int branches_read(st_repo *repo);
int branch_next(const char **p, char *out, u32 cap);
void branch_of(const st_repo *repo, char *out, u32 cap);
int branch_url(const st_repo *repo, const char *branch, char *out, u32 cap);

int tags_read(const char *name, const char *prefix, char *list, u32 cap);

/* listed.c */
void listed_load(void);                                        /* what the repositories listed the last time */
void listed_save(const st_repo *repos, u32 nrepos, const st_app *apps, u32 napps, const st_app *old, u32 nold);

/* channel.c */
void channel_load(void);
int channel_possible(void);
void channel_url(char *out, u32 cap);
void channels_read(void);

/* ihu_version.c */
void detect_ihu(void);
u32 parse_ihu(js_node *n);
void ihu_load_any(void);
int ihu_made_for(const st_app *a);
int ihu_ok(const st_app *a);                                   /* the same, unless the user switched the check off */
void ihu_text(u32 m, char *out, u32 cap);

/* package.c */
typedef struct { char id[32], version[32], view[128], icon[128], icon_ota[128], name[64], build[24], service[4][64]; } st_manifest;   /* as written; "" = not there. service: what the unit starts by itself */
void manifest_read(const u8 *raw, u32 n, st_manifest *m);
int store_lost(const st_app *a, st_manifest *m);               /* saved.c: this app is on the unit, and only the record of it is gone; m: what is there */
const char *unrecorded(st_app *a);                             /* saved.c: its state when there is no record of it: available, lost or foreign */
void utf8_trim(char *s);                                       /* drops a character that was cut in two at the end */
/* app->url is an address, or a path that begins with '\\': a VBF on a USB stick, or a zip that previous.c kept */
typedef struct { char icon[128], icon_ota[128], view[128]; u32 files, total, version_code; } pkg_info;
const char *get_package(u32 job, const st_app *app, pkg_info *info, char *err, u32 errcap);

/* arbiter.c */
#define HANDOFF_DIR "\\HDD3\\homebrew\\Store"               /* the Store's files outside its own folder */
int pack_app(const char *zip, const char *base, const char *over);     /* an app folder as a package; over: the Store itself, with these files on top */

/* cpu.c */
const char *cpu_check(const char *dir, const char *view, char *err, u32 cap);
const char *service_check(const char *dir, char *err, u32 cap);        /* the same for what the unit starts by itself, and only for what is certain */

/* needs.c */
const char *needs_check(const char *dir, char *err, u32 cap);          /* the libraries and functions of what the unit starts by itself: 0, or what is missing for certain */

/* background.c */
int background_runs(void);                                     /* a round of it goes on: a test, or the updates */
int background_working(void);                                  /* the job that runs now was begun by it: nobody is watching */
const char *background_before(u32 id, u32 code, const char *name);       /* around each app of its queue, code: the version it gets. 0, or why it is not to be done */
void background_after(u32 id, u32 code, const char *why);
void background_handover(void);                                /* another version of the Store takes over: no crash either */
int background_boots(void);                                    /* the unit is to start the service by itself for it */
void background_json(st_buf *b);                               /* with the lock held */

/* autostart.c */
int boot_line(const char *path, int on);
void manifest_back(const char *path);

/* where an installation comes from, if not from a repository */
#define FROM_USB 1
#define FROM_KEPT 2
int store_start_install_from(const st_app *app, const char *repo, int from, int replace);
int store_start_selfupdate_from(const st_app *app, int from);

const char *uninstall_one(u32 job, u32 id);                    /* within a job: an app the Store installed; 0, or why it is still there (install.c) */

/* leave.c */
void leave_load(void);
int leave_stayed(void);                                        /* the unit was asked to remove Homebrew the last time, and did not */

/* previous.c */
int previous_pack(u32 id);                                     /* packs the installed version; it counts only after ... */
int previous_commit(u32 id, const char *name, const char *version, u32 code, const char *repo);     /* ... this */
void previous_unpack(u32 id);                                  /* or forget it, and leave the one before */
void previous_drop(u32 id);
void previous_json(st_buf *b, u32 id);
void trial_begin(u32 code);

/* usb.c */
typedef struct { char names[4][24]; u32 n; } sticks_t;         /* the USB sticks, as folders of the root */
void sticks_find(sticks_t *s);
void usb_json(st_buf *b);

/* repos.c */
void repos_append(const char *url);                            /* with the lock held, and only while there is room */

/* autoadd.c */
void auto_load(void);
void auto_add(void);                                           /* what was found, if that is on; waits for the job that runs */
int auto_is(const char *url);                                  /* these three with the lock held: was it added by itself */
void auto_chosen(const char *url);                             /* the user adds it */
void auto_removed(const char *url);                            /* the user has removed it: it is not added by itself again */

/* discover.c */
int discover_looks(void);
int discover_name(u32 i, char *full, u32 cap);                 /* with the lock held: "user/repo" of the i-th one; 0: there is none, or the last look failed */
void asks_load(void);
void proxy_load(void);
int index_app(js_node *n, const char *base, st_app *a);        /* one entry of an index; 0: it cannot be installed */
void discover_json(st_buf *b);

/* telemetry.c */
void telemetry_load(void);
void telemetry_after_refresh(int online);
void telemetry_json(st_buf *b);                                /* with the lock held */

/* notify.c */
void notify_load(void);
void notify_look(void);                                        /* after the repositories were read: updates and apps that are new */
void notify_found(void);                                       /* after a search: repositories that are new */
void notify_loading(const st_app *app, int same);              /* it is downloaded. same: what is installed with its ID is the same app */
void notify_loaded(const st_app *app, int same, int update, int ok);   /* and that is over: takes the place of the one before */
void notify_updated_self(void);
void notify_self(const char *version);                         /* the Store updates itself; 0: that has ended */
void notify_off(const char *why);                              /* switches all of them off; why: for the user to read */
void notify_json(st_buf *b);                                   /* with the lock held */

/* page.c */
int page_path(const char *from, const char *ref, char *out, u32 cap);     /* where a file below the index is; 0: not allowed */
void page_first(int (*stopped)(void));                         /* a refresh lets a page that the user waits for go first */

/* icons.c */
int icon_png(const u8 *p, u32 n);

/* install.c */
void copy_icon(const char *appdir, const char *file, const char *kind, u32 id);
