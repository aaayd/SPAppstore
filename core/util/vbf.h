/* vbf.h - the app inside a VBF made for installing from a USB stick */
#pragma once
#include "platform/platform.h"

int vbf_is(const char *path);                         /* 1: the file is a VBF, going by how it starts */
/* writes the files the VBF puts into an app's folder into a zip, as repositories hold it; 0, or -1 and why not */
int vbf_to_zip(const char *vbf, const char *zip, u32 max_total, char *err, u32 errcap);
