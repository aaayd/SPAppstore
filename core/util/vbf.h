/* vbf.h - the app inside a VBF made for installing from a USB stick */
#pragma once
#include "platform/platform.h"

int vbf_is(const char *path);                         /* 1: the file is a VBF, going by how it starts */
/* writes the files the VBF puts into an app's folder into a zip, as repositories hold it, and checks every checksum on
 * the way; done (or 0) counts the bytes read. 0, or -1 and why not */
int vbf_to_zip(const char *vbf, const char *zip, u32 max_total, volatile u32 *done, char *err, u32 errcap);
/* a quick look, which skips over all else: the ID of the app in it, and the contents of the named files of its folder, of
 * up to max bytes each. The caller has set up the buffers, and frees them. 0, or -1 and why it is no app */
int vbf_look(const char *vbf, const char *const *names, st_buf *parts, u32 nparts, u32 max, u32 *id, char *err, u32 errcap);
