/* platform.h - what the service needs of the system it runs on */
#pragma once
#include "util/util.h"

/* Paths are UTF-8 with backslashes, as on the unit ("\\HDD3\\Qt\\..."). On a PC
 * the platform layer puts them under the --root folder. */
void pl_init(const char *root);
void *pl_alloc(u32 n);                                /* zeroed; NULL on failure */
void pl_free(void *p);
u32 pl_ticks(void);
void pl_sleep(u32 ms);
int pl_log_open(const char *path);                    /* 0 ok, -1: another process has it */
void pl_log_share(const char *app, const char *program);   /* from here on also to the folder all apps share (ihu/applog.h) */
void pl_log(const char *fmt, ...);
void pl_now(u32 *days, u32 *seconds);                 /* days since 1 Jan year 0, seconds in the day (UTC) */
void pl_random(u8 *buf, u32 n);

typedef void *pl_file;
pl_file pl_open(const char *path, int write);         /* write: create or truncate */
int pl_read(pl_file f, void *buf, u32 n);             /* bytes read, -1 on error */
int pl_write(pl_file f, const void *buf, u32 n);      /* 0 ok, -1 error */
int pl_seek(pl_file f, u32 pos);
u32 pl_size(pl_file f);
void pl_close(pl_file f);
int pl_exists(const char *path);
int pl_isdir(const char *path);
int pl_mkdirs(const char *path);
int pl_delete(const char *path);
int pl_rmtree(const char *path);
int pl_rename(const char *from, const char *to);
int pl_copy(const char *from, const char *to);
int pl_copy_open(const char *from, const char *to);     /* of a file that is being written, and all the way to the disk */
int pl_free_mb(const char *path);                     /* -1 if unknown */
int pl_space_mb(const char *path, u32 *total);        /* the same, and how much the drive holds */
void *pl_read_all(const char *path, u32 *size, u32 max); /* terminated with a 0 byte */
int pl_write_all(const char *path, const void *data, u32 n);
int pl_overwrite(const char *path, const void *data, u32 n);     /* a file that is there, in one write: it is never missing, not even for a moment */
typedef void (*pl_list_fn)(void *ctx, const char *name, int isdir);
int pl_list(const char *dir, pl_list_fn fn, void *ctx);
int pl_list_complete(const char *dir, pl_list_fn fn, void *ctx);  /* fail also if the listing stops early */
int pl_written(const char *path, u32 *days, u32 *seconds);      /* when a file was last written to, as pl_now, to the minute; 0 ok */

int pl_net_init(void);
int parse_ip(const char *s, u32 *out);                /* "1.2.3.4", in network order; 0 if it is not one */
int pl_connect(const char *host, u16 port, u32 timeout_ms, char *why, u32 whycap);   /* socket or -1; the timeout is for the name and
                                                       * for each address, all addresses together get twice that */
void pl_net_stop(int (*stopped)(void));               /* pl_connect gives up when this says so; 0: never */
int pl_allow_out(int on);                             /* adds / takes back the two rules of net/allow.c; 0 ok */
int pl_net_blocked(void);                             /* 1 and clears if a connection was refused by the unit's firewall */
int pl_listen_loopback(u16 port);
int pl_accept(int ls, u32 timeout_ms);                /* socket, -1 error, -2 timeout */
int pl_send(int s, const void *buf, u32 n);           /* 0 ok, -1 error */
int pl_recv(int s, void *buf, u32 n, u32 timeout_ms); /* bytes, 0 closed, -1 error, -2 timeout */
void pl_closesock(int s);
int pl_thread(void (*fn)(void *), void *arg);
void pl_lock(void);
void pl_unlock(void);
void *pl_shared(const wchar_t *name, u32 size);
int pl_stick_lock(u32 ms);                             /* 1: nobody else of ours writes to a USB stick until pl_stick_unlock */
void pl_stick_unlock(void);
int pl_single_instance(void);                         /* 0 if another service already runs */
int pl_spawn(const char *path, int installer);        /* starts a program of the Store; 0 ok */
void pl_exit(void);                                   /* ends this process at once */
int pl_board(u32 *revision, u32 *structure);          /* the unit's board, from its system driver; -1 if not to be had */
typedef struct { u32 cores, cpu_level, cpu_revision, features, ram_mb, ram_free_mb, os[3]; } pl_hw;     /* 0: not known */
void pl_hardware(pl_hw *h);
enum { CAR_MODEL, CAR_ENGINE, CAR_PROPULSION, CAR_GEARBOX, CAR_LEVEL, CAR_AMPLIFIER, CAR_STEERING, CAR_DISPLAY, CAR_HEADUP, CAR_CONNECTIVITY, CAR_CODES };
void pl_car(int *code, int *year);                    /* the car's settings, as the unit's numbers, and the model year; -1: not known. It may never
                                                       * return, or end the program: see telemetry.c */
int year_of(char c);
int pl_notify_install(int type, const char *id, const char *path);   /* IPI_QtArbiter::NotifyInstall: 0 update, 1 install, 2 uninstall; 0 = taken */
int pl_open_app(const char *id);                      /* IPI_QtArbiter::RequestActivateQtApplication; 0 = taken */
int pl_library_folder(char *out, u32 cap);            /* where the unit has its Qt; 0 ok */
int pl_library_has(const char *library, const char *function);         /* 1 or 0, asked only of those this service is linked to; -1: cannot be told */
int pl_library_loads(const char *library);            /* asks the unit's loader. 0: there is none of that name; else there is, and it was loaded, or it is not known */
typedef void (*pl_program_fn)(void *ctx, const char *name);
int pl_programs(pl_program_fn fn, void *ctx);         /* the file name of each program that runs; 0, or -1: not to be had */
u32 pl_uptime(void);                                  /* ms since the unit started */
int pl_reboot(void);                                  /* restarts the unit; -1 if refused. On a PC it only writes to the log */
void pl_spawn_args(const char *args);                 /* PC only: the options a started program is given */
