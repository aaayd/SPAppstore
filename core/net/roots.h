/* roots.h - the trusted roots, from roots.c to http.c */
#pragma once
#include <bearssl.h>
#include "util/util.h"

extern br_x509_trust_anchor *g_tas;
extern u32 g_ntas;
