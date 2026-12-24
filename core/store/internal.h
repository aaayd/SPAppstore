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
u32 job_begin(const char *kind, const char *app);              /* its number; 0: another job is running */
int job_start(const char *kind, void (*thread)(void *));       /* the same, and a thread that gets the number */
void job_phase(u32 job, const char *phase, u32 total);         /* these four do nothing for a job no longer shown */
void job_app(u32 job, const char *app);
void job_done(u32 job, u32 bytes);
void job_end(u32 job, const char *error);                      /* 0: it went well */
void net_begin(void);                                          /* around all network use of a job */
void net_end(void);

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
typedef struct { char icon[128], icon_ota[128]; u32 files, total, version_code; } pkg_info;
const char *get_package(u32 job, const st_app *app, pkg_info *info, char *err, u32 errcap);

/* install.c */
void copy_icon(const char *appdir, const char *file, const char *kind, u32 id);
