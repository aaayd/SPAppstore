/* zip.h - reading and writing zip archives */
#pragma once
#include "platform/platform.h"

typedef struct {
  char name[260];            /* '/' separators, as stored */
  u32 csize, usize, crc, offset;
  u16 method;
  int isdir;
} zip_entry;
typedef struct {
  pl_file f;
  u8 *cd; u32 cdlen, count, fsize;
} zip_t;
int zip_open(zip_t *z, const char *path, char *err, u32 errcap);
void zip_close(zip_t *z);
int zip_entry_at(zip_t *z, u32 *pos, zip_entry *e);   /* 0 ok, 1 end, -1 corrupt */
/* extracts one entry to a file, or to memory when out_mem is given (max bytes) */
int zip_extract(zip_t *z, const zip_entry *e, const char *dst, u8 **out_mem, u32 max,
                char *err, u32 errcap);
u32 st_crc32(u32 crc, const u8 *p, u32 n);
/* writes a zip, files stored as they are */
typedef struct { pl_file f; u8 *cd; u32 cdlen, cdcap, pos, count, len, crc; int bad; } zip_out;   /* len, crc: of the file being written */
int zip_out_open(zip_out *z, const char *path);
int zip_out_add(zip_out *z, const char *name, const void *data, u32 n);
int zip_out_begin(zip_out *z, const char *name);      /* or a file in pieces, of a size not known yet */
int zip_out_data(zip_out *z, const void *data, u32 n);
int zip_out_end(zip_out *z);
int zip_out_close(zip_out *z);                        /* 0 = every byte is written */
