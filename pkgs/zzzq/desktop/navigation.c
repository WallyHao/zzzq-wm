// Native wlroots swipe signals and short-lived, output-clipped navigation frames.
#include "server.h"
#include "view.h"
#include <stdlib.h>
#include <wlr/types/wlr_cursor.h>
#include <wlr/types/wlr_pointer.h>
#include <wlr/types/wlr_compositor.h>
#include <wlr/util/transform.h>

struct swipe {
    struct wl_listener begin, update, end;
    void (*notify)(int, double, double);
};

static void begin(struct wl_listener *listener, void *data) {
    struct swipe *s = wl_container_of(listener, s, begin);
    struct wlr_pointer_swipe_begin_event *e = data;
    s->notify(e->fingers == 3 ? 1 : 0, 0, 0);
}

static void update(struct wl_listener *listener, void *data) {
    struct swipe *s = wl_container_of(listener, s, update);
    struct wlr_pointer_swipe_update_event *e = data;
    s->notify(e->fingers == 3 ? 2 : 0, e->dx, e->dy);
}

static void end(struct wl_listener *listener, void *data) {
    struct swipe *s = wl_container_of(listener, s, end);
    struct wlr_pointer_swipe_end_event *e = data;
    s->notify(e->cancelled ? 0 : 3, 0, 0);
}

struct swipe *listen_swipe(struct wlr_cursor *cursor, void (*notify)(int, double, double)) {
    struct swipe *s = calloc(1, sizeof(*s));
    if (!s) return NULL;
    s->notify = notify;
    s->begin.notify = begin;
    s->update.notify = update;
    s->end.notify = end;
    wl_signal_add(&cursor->events.swipe_begin, &s->begin);
    wl_signal_add(&cursor->events.swipe_update, &s->update);
    wl_signal_add(&cursor->events.swipe_end, &s->end);
    return s;
}

void unlisten_swipe(struct swipe *s) {
    wl_list_remove(&s->begin.link);
    wl_list_remove(&s->update.link);
    wl_list_remove(&s->end.link);
    free(s);
}

static bool passthrough(struct wlr_scene_buffer *buf, double *x, double *y) {
    return false;
}

struct wlr_scene_tree *slide_create(struct qw_view *bar, int x, int y) {
    struct wlr_scene_tree *tree = wlr_scene_tree_create(bar->server->scene_windows_layers[LAYER_BRINGTOFRONT]);
    if (tree) wlr_scene_node_set_position(&tree->node, x, y);
    return tree;
}

void slide_rect(struct wlr_scene_tree *tree, int x, int y, int w, int h, int rgb) {
    float color[] = {(rgb >> 16) / 255.f, ((rgb >> 8) & 255) / 255.f, (rgb & 255) / 255.f, 1};
    struct wlr_scene_rect *r = wlr_scene_rect_create(tree, w, h, color);
    if (r) wlr_scene_node_set_position(&r->node, x, y);
}

// Premultiplied soft halo around a crisp core. Clip to the active output.
void slide_glow(struct wlr_scene_tree *tree, int cx, int cy, int half,
                int w, int h, int rgb, float intensity) {
    static const float alpha[] = {1.f, .26f, .14f, .08f};
    for (int i = 3; i >= 0; --i) {
        int dx = half + 8*i, dy = 2 + 2*i;
        struct wlr_box bounds = {cx-dx, cy-dy, 2*dx, 2*dy};
        struct wlr_box clip = {0, 0, w, h}, part;
        if (!wlr_box_intersection(&part, &bounds, &clip)) continue;
        float a = alpha[i] * intensity;
        float color[] = {(rgb >> 16) * a/255, ((rgb >> 8) & 255) * a/255,
                         (rgb & 255) * a/255, a};
        struct wlr_scene_rect *r = wlr_scene_rect_create(tree, part.width, part.height, color);
        if (r) wlr_scene_node_set_position(&r->node, part.x, part.y);
    }
}

// Capture the committed buffers once per transition, including border strips.
// No client pointers survive here. Each scene node owns its reference to the
// underlying wlr_buffer. Python pins Qtile's borrowed Cairo border pixels.
struct part {
    struct part *next;
    struct wlr_scene_buffer *copy;
    struct wlr_box bounds;
    struct wlr_fbox source;
};

static void capture(struct part **parts, struct wlr_scene_tree *out,
                    struct wlr_scene_tree *src, int x, int y) {
    struct wlr_scene_node *node;
    wl_list_for_each(node, &src->children, link) {
        if (!node->enabled) continue;
        int left = x + node->x, top = y + node->y;
        if (node->type == WLR_SCENE_NODE_TREE) {
            capture(parts, out, wlr_scene_tree_from_node(node), left, top);
            continue;
        }
        if (node->type != WLR_SCENE_NODE_BUFFER) continue;
        struct wlr_scene_buffer *b = wlr_scene_buffer_from_node(node);
        struct wlr_scene_surface *s = wlr_scene_surface_try_from_buffer(b);
        struct wlr_buffer *buf = s && s->surface->buffer ? &s->surface->buffer->base : b->buffer;
        if (!buf) continue;
        int w = b->dst_width ? b->dst_width : buf->width;
        int h = b->dst_height ? b->dst_height : buf->height;
        struct part *item = calloc(1, sizeof(*item));
        if (!item) continue;
        item->copy = wlr_scene_buffer_create(out, buf);
        if (!item->copy) {
            free(item);
            continue;
        }
        item->copy->point_accepts_input = passthrough;
        wlr_scene_buffer_set_transform(item->copy, b->transform);
        item->bounds = (struct wlr_box){left, top, w, h};
        item->source = b->src_box;
        if (wlr_fbox_empty(&item->source))
            item->source = (struct wlr_fbox){0, 0, buf->width, buf->height};
        item->next = *parts;
        *parts = item;
    }
}

struct part *slide_capture(struct wlr_scene_tree *out, struct qw_view *win) {
    struct part *parts = NULL;
    capture(&parts, out, win->content_tree, 0, 0);
    return parts;
}

void slide_release(struct part *item) {
    while (item) {
        struct part *next = item->next;
        free(item);
        item = next;
    }
}

void slide_move(struct part *item, int x, int y, int width, int height) {
    struct wlr_box clip = {0, 0, width, height};
    for (; item; item = item->next) {
        struct wlr_scene_buffer *copy = item->copy;
        struct wlr_box bounds = item->bounds, part;
        bounds.x += x;
        bounds.y += y;
        bool visible = wlr_box_intersection(&part, &bounds, &clip);
        wlr_scene_node_set_enabled(&copy->node, visible);
        if (!visible) continue;
        struct wlr_fbox region = {
            (double)(part.x - bounds.x) / bounds.width, (double)(part.y - bounds.y) / bounds.height,
            (double)part.width / bounds.width, (double)part.height / bounds.height
        };
        wlr_fbox_transform(&region, &region, wlr_output_transform_invert(copy->transform), 1, 1);
        struct wlr_fbox box = item->source;
        box.x += region.x * box.width;
        box.y += region.y * box.height;
        box.width *= region.width;
        box.height *= region.height;
        wlr_scene_buffer_set_source_box(copy, &box);
        wlr_scene_buffer_set_dest_size(copy, part.width, part.height);
        wlr_scene_node_set_position(&copy->node, part.x, part.y);
    }
}
