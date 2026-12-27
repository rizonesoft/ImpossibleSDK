/* Compiles every public and part header of the Impossible SDK as C++23. */
#include <impossible/appearance.h>
#include <impossible/base.h>
#include <impossible/calendar.h>
#include <impossible/clipboard.h>
#include <impossible/file.h>
#include <impossible/file_test.h>
#include <impossible/fonts.h>
#include <impossible/gpu.h>
#include <impossible/pointer.h>
#include <impossible/settings.h>
#include <impossible/text.h>
#include <impossible/thread.h>
#include <impossible/uia.h>
#include <impossible/win_host.h>
#include <impossible/window.h>
#include <impossible/worker.h>
#include <impossible/sound.h>
#include "bmp.h"
#include "calendar.h"
#include "calendar_data.h"
#include "calendar_days.h"
#include "calendar_text.h"
#include "button_internal.h"
#include "calendar_view_internal.h"
#include "check_mark.h"
#include "checksum.h"
#include "mix.h"
#include "deflate.h"
#include "gif.h"
#include "ico.h"
#include "image.h"
#include "inflate.h"
#include "png.h"
#include "resample_data.h"
#include "unicode.h"
#include "unicode_data.h"
#include "accelerator.h"
#include "accent.h"
#include "access_key.h"
#include "access_key_utf8.h"
#include "animate.h"
#include "curve.h"
#include "bidi.h"
#include "breaks.h"
#include "button.h"
#include "clip.h"
#include "command.h"
#include "controls/button.h"
#include "controls/check_box.h"
#include "content_dialog_internal.h"
#include "controls/content_dialog.h"
#include "controls/info_badge.h"
#include "controls/listview.h"
#include "controls/menu.h"
#include "controls/scroll_bar.h"
#include "controls/scroll_view.h"
#include "controls/calendar_view.h"
#include "controls/text_box.h"
#include "controls/number_box.h"
#include "controls/navigation_view.h"
#include "edit.h"
#include "controls/title_bar.h"
#include "controls/toggle.h"
#include "controls/tooltip.h"
#include "dirty.h"
#include "draw.h"
#include "engine.h"
#include "fallback.h"
#include "focus.h"
#include "font.h"
#include "font_variable.h"
#include "fontset.h"
#include "frame.h"
#include "gesture.h"
#include "glyphs.h"
#include "gpos.h"
#include "navigation_view_internal.h"
#include "number.h"
#include "paragraph.h"
#include "caret.h"
#include "gradient.h"
#include "gsub.h"
#include "host.h"
#include "icon.h"
#include "icon_data.h"
#include "icon_more_data.h"
#include "input.h"
#include "layer.h"
#include "layout.h"
#include "list.h"
#include "list_view_model.h"
#include "material.h"
#include "menu_flyout.h"
#include "panels.h"
#include "path.h"
#include "peer.h"
#include "peer_internal.h"
#include "picture.h"
#include "placement.h"
#include "popup.h"
#include "resources.h"
#include "scroll_pane.h"
#include "scroller.h"
#include "selection_model.h"
#include "shadow.h"
#include "shape_joining.h"
#include "simd/simd.h"
#include "states.h"
#include "strings/commands.h"
#include "template.h"
#include "template_data.h"
#include "text.h"
#include "theme.h"
#include "theme_data.h"
#include "transform.h"
#include "transition.h"
#include "tree.h"

/* Programs that were built before keep the numbers that they were built with. */
static_assert(IM_CLIPBOARD_OK == 0 && IM_CLIPBOARD_ERR_INVALID == 1 && IM_CLIPBOARD_ERR_BUSY == 2 && IM_CLIPBOARD_ERR_NO_DATA == 3 &&
              IM_CLIPBOARD_ERR_MALFORMED == 4 && IM_CLIPBOARD_ERR_TOO_LARGE == 5 && IM_CLIPBOARD_ERR_OUT_OF_MEMORY == 6 &&
              IM_CLIPBOARD_ERR_PARTIAL == 7 && IM_CLIPBOARD_ERR_SYSTEM == 8 && IM_CLIPBOARD_ERR_LOST == 9 &&
              IM_CLIPBOARD_ERR_CHANGED == 10 && IM_CLIPBOARD_ERR_CANCELLED == 11);

void im_cxx_header_probe(size_t bytes) {
    (void)im_clipboard_sequence;
    (void)im_clipboard_try_set_text_if_seq;
    (void)im_clipboard_try_get_text_bounded;
    im_free(im_alloc(bytes));
}
