/* internal.h - what the files of store/ share, and nobody else needs */
#pragma once
#include "store/store.h"

/* saved.c */
void data_path(char *out, u32 cap, const char *name);          /* a file in the Store's data folder */
void app_root(char *out, u32 cap, u32 id);
void icon_path(char *out, u32 cap, const char *kind, u32 id);  /* kind: "APPICON" or "OTAICON" */
void save_repos(void);
void save_installed(void);

/* jobs.c */
u32 job_begin(const char *kind, const char *app);              /* its number; 0: another job is running. A refresh gives way */
int job_start(const char *kind, void (*thread)(void *));       /* the same, and a thread that gets the number */
int job_busy(void);                                            /* is another job running than a refresh, which is stopped by this */
int job_waits(void);                                           /* is any job running: what goes on beside them lets it go first */
int job_stopped(u32 job);                                      /* a refresh: something else took its place */
void job_phase(u32 job, const char *phase, u32 total);         /* these four do nothing for a job no longer shown */
void job_app(u32 job, const char *app);
void job_done(u32 job, u32 bytes);
void job_end(u32 job, const char *error);                      /* 0: it went well */
void net_begin(void);                                          /* around all network use of a job */
void net_end(void);
int net_wanted(void);                                          /* somebody waits in net_begin */

/* install.c */
#define INSTALL_STUCK "The unit started to install the app and has not finished."
const char *install_listed(u32 job, u32 repo, u32 id, char *err, u32 errcap);     /* within a job: what a repository lists, but not in another app's place */

/* queue.c */
void queue_json(st_buf *b);                                    /* with the lock held */

/* logs.c */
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
typedef struct { char id[32], version[32], view[128], icon[128], icon_ota[128], name[64], build[24]; } st_manifest;   /* as written; "" = not there */
void manifest_read(const u8 *raw, u32 n, st_manifest *m);
void utf8_trim(char *s);                                       /* drops a character that was cut in two at the end */
/* app->url is an address, or a path that begins with '\\': a VBF on a USB stick, or a zip that previous.c kept */
typedef struct { char icon[128], icon_ota[128], view[128]; u32 files, total, version_code; } pkg_info;
const char *get_package(u32 job, const st_app *app, pkg_info *info, char *err, u32 errcap);

/* arbiter.c */
#define HANDOFF_DIR "\\HDD3\\homebrew\\Store"               /* the Store's files outside its own folder */
int pack_app(const char *zip, const char *base, const char *over);     /* an app folder as a package; over: the Store itself, with these files on top */

/* where an installation comes from, if not from a repository */
#define FROM_USB 1
#define FROM_KEPT 2
int store_start_install_from(const st_app *app, const char *repo, int from, int replace);
int store_start_selfupdate_from(const st_app *app, int from);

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

/* discover.c */
void asks_load(void);
int index_app(js_node *n, const char *base, st_app *a);        /* one entry of an index; 0: it cannot be installed */
void discover_json(st_buf *b);

/* icons.c */
int icon_png(const u8 *p, u32 n);

/* install.c */
void copy_icon(const char *appdir, const char *file, const char *kind, u32 id);
