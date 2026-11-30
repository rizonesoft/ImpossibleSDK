/* Compiles every public and part header of the Impossible SDK as C++23. */
#include <impossible/base.h>
#include <impossible/file.h>
#include <impossible/text.h>
#include <impossible/win_host.h>
#include <impossible/window.h>
#include "parts/bmp/bmp.h"
#include "parts/checksum/checksum.h"
#include "parts/deflate/deflate.h"
#include "parts/gif/gif.h"
#include "parts/ico/ico.h"
#include "parts/image/image.h"
#include "parts/inflate/inflate.h"
#include "parts/png/png.h"
#include "parts/unicode/unicode.h"
#include "parts/unicode/unicode_data.h"
#include "ui/accent.h"
#include "ui/animate.h"
#include "ui/button.h"
#include "ui/clip.h"
#include "ui/dirty.h"
#include "ui/draw.h"
#include "ui/font.h"
#include "ui/frame.h"
#include "ui/gradient.h"
#include "ui/host.h"
#include "ui/input.h"
#include "ui/layer.h"
#include "ui/layout.h"
#include "ui/material.h"
#include "ui/panels.h"
#include "ui/path.h"
#include "ui/picture.h"
#include "ui/resources.h"
#include "ui/shadow.h"
#include "ui/states.h"
#include "ui/template.h"
#include "ui/template_data.h"
#include "ui/text.h"
#include "ui/theme.h"
#include "ui/theme_data.h"
#include "ui/transform.h"
#include "ui/transition.h"
#include "ui/tree.h"

void *im_cxx_header_probe(size_t bytes) {
    void *p = im_alloc(bytes);
    if (p) {
        im_free(p);
    }
    return p;
}
