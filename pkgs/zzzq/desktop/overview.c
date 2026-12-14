// Read the same scene graph as Qtile. The Internal owns the replica tree.
// No client configure events, input forwarding, readback or files.
#include "internal-view.h"
#include <wlr/types/wlr_compositor.h>
#include <wlr/util/transform.h>

static bool passthrough(struct wlr_scene_buffer *buf, double *x, double *y) {
    return false;
}

struct wlr_scene_tree *overview_create(struct qw_view *dock) {
    return wlr_scene_tree_create(dock->content_tree);
}

void overview_destroy(struct wlr_scene_tree *tree) {
    wlr_scene_node_destroy(&tree->node);
}

// Reuse the dock's painted frame above earlier client replicas. Leave
// pointer coordinates relative to the full dock, including during a drag.
void overview_frame(struct wlr_scene_tree *tree, struct qw_internal_view *dock,
                    int x, int y, int width, int height) {
    struct wlr_scene_buffer *frame = wlr_scene_buffer_create(tree, dock->buffer);
    if (!frame) return;
    double scale = dock->scale;
    struct wlr_fbox crop = {
        x * scale, y * scale, width * scale, height * scale
    };
    frame->point_accepts_input = passthrough;
    wlr_scene_buffer_set_source_box(frame, &crop);
    wlr_scene_buffer_set_dest_size(frame, width, height);
    wlr_scene_node_set_position(&frame->node, x, y);
}

static int copy_tree(struct wlr_scene_tree *out, struct wlr_scene_tree *src,
                     int x, int y, double scale, struct wlr_box *bounds, int limit) {
    struct wlr_scene_node *node;
    int count = 0;
    wl_list_for_each(node, &src->children, link) {
        if (!node->enabled) continue;
        int left = x + node->x * scale, top = y + node->y * scale;
        if (node->type == WLR_SCENE_NODE_TREE) {
            count += copy_tree(out, wlr_scene_tree_from_node(node), left, top, scale, bounds, limit);
            continue;
        }
        if (node->type != WLR_SCENE_NODE_BUFFER) continue;
        struct wlr_scene_buffer *buf = wlr_scene_buffer_from_node(node);
        struct wlr_scene_surface *surface = wlr_scene_surface_try_from_buffer(buf);
        if (!surface || !surface->surface->buffer) continue;
        int w = buf->dst_width ? buf->dst_width : surface->surface->current.width;
        int h = buf->dst_height ? buf->dst_height : surface->surface->current.height;
        if (!out) {
            struct wlr_box part = {left, top, w, h};
            if (bounds->width) {
                int right = bounds->x + bounds->width, bottom = bounds->y + bounds->height;
                if (left < bounds->x) bounds->x = left;
                if (top < bounds->y) bounds->y = top;
                bounds->width = (right > left+w ? right : left+w) - bounds->x;
                bounds->height = (bottom > top+h ? bottom : top+h) - bounds->y;
            } else {
                *bounds = part;
            }
            continue;
        }
        if (w * scale < 1 || h * scale < 1) continue;
        // Replicas are not clipped by the Internal surface. Crop rows at
        // the output boundary, including when a second output is above us.
        int height = h * scale;
        if (top >= limit || top + height <= 0) continue;
        struct wlr_fbox src_box = buf->src_box;
        if (top < 0 || top + height > limit) {
            int start = top < 0 ? -top : 0;
            int end = top + height > limit ? limit - top : height;
            struct wlr_fbox visible = {0, (double)start/height, 1, (double)(end-start)/height};
            wlr_fbox_transform(&visible, &visible, wlr_output_transform_invert(buf->transform), 1, 1);
            if (wlr_fbox_empty(&src_box)) {
                src_box.width = surface->surface->buffer->base.width;
                src_box.height = surface->surface->buffer->base.height;
            }
            src_box.x += visible.x * src_box.width;
            src_box.y += visible.y * src_box.height;
            src_box.width *= visible.width;
            src_box.height *= visible.height;
            top += start;
            height = end - start;
        }
        struct wlr_scene_buffer *copy =
            wlr_scene_buffer_create(out, &surface->surface->buffer->base);
        if (!copy) continue;
        copy->point_accepts_input = passthrough;
        wlr_scene_buffer_set_source_box(copy, &src_box);
        wlr_scene_buffer_set_transform(copy, buf->transform);
        wlr_scene_buffer_set_dest_size(copy, w * scale, height);
        wlr_scene_node_set_position(&copy->node, left, top);
        count++;
    }
    return count;
}

int overview_copy(struct wlr_scene_tree *out, struct qw_view *win,
                  int x, int y, int width, int height, int limit) {
    // A hidden client's last committed buffer can differ from its layout
    // dimensions. Fit the whole surface tree including subsurface offsets.
    struct wlr_box bounds = {0};
    copy_tree(NULL, win->content_tree, 0, 0, 1, &bounds, limit);
    if (!bounds.width || !bounds.height) return 0;
    double sx = (double)width / bounds.width, sy = (double)height / bounds.height;
    double scale = sx < sy ? sx : sy;
    x += (width - bounds.width * scale) / 2 - bounds.x * scale;
    y += (height - bounds.height * scale) / 2 - bounds.y * scale;
    return copy_tree(out, win->content_tree, x, y, scale, NULL, limit);
}

// Sample commit counters only while the overview is open. No persistent
// pointers to client surfaces or listeners surviving a window's destruction.
static uint32_t version(struct wlr_scene_tree *tree) {
    struct wlr_scene_node *node;
    uint32_t value = 0;
    wl_list_for_each(node, &tree->children, link) {
        if (!node->enabled) continue;
        if (node->type == WLR_SCENE_NODE_TREE) {
            value = value * 31 + version(wlr_scene_tree_from_node(node));
        } else if (node->type == WLR_SCENE_NODE_BUFFER) {
            struct wlr_scene_surface *s =
                wlr_scene_surface_try_from_buffer(wlr_scene_buffer_from_node(node));
            if (s) value = value * 31 + s->surface->current.seq;
        }
    }
    return value;
}

uint32_t overview_version(struct qw_view *win) {
    return version(win->content_tree);
}
