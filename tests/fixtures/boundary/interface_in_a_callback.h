#pragma once
#include <impossible/base.h>

#pragma clang diagnostic ignored "-Wvisibility" /* It is declared nowhere: the callback alone names it. */
typedef void (*im_planted_made)(IM_CONTEXT void *user, struct IUnknown *made);
