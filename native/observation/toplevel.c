/* Look up grim's foreign-toplevel identifier for an exact Hyprland address. */
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wayland-client.h>
#include "ext-foreign-toplevel-list-v1.h"

/* Hyprland toplevel mapping v1 ABI, see LICENSE. */
static const struct wl_interface mapping_handle;
static const struct wl_interface *ext_mapping[] = {
    &mapping_handle, &ext_foreign_toplevel_handle_v1_interface
};
static const struct wl_interface *wlr_mapping[] = {&mapping_handle, NULL};
static const struct wl_message manager_requests[] = {
    {"get_window_for_toplevel", "no", ext_mapping},
    {"get_window_for_toplevel_wlr", "no", wlr_mapping},
    {"destroy", "", NULL},
};
static const struct wl_message mapping_requests[] = {{"destroy", "", NULL}};
static const struct wl_message mapping_events[] = {
    {"window_address", "uu", NULL}, {"failed", "", NULL},
};
static const struct wl_interface mapping_handle = {
    "hyprland_toplevel_window_mapping_handle_v1", 1, 1, mapping_requests, 2, mapping_events
};
static const struct wl_interface mapping_manager = {
    "hyprland_toplevel_mapping_manager_v1", 1, 3, manager_requests, 0, NULL
};

struct toplevel {
    char *identifier;
    uint64_t address;
    struct toplevel *next;
};

static struct {
    uint32_t list_name;
    struct wl_proxy *mapper;
    struct toplevel *windows;
} state;

static void mapped(void *data, struct wl_proxy *handle, uint32_t high, uint32_t low)
{
    struct toplevel *window = data;
    window->address = ((uint64_t)high << 32) | low;
    (void)handle;
}

static void mapping_failed(void *data, struct wl_proxy *handle) { (void)data; (void)handle; }

static void closed(void *data, struct ext_foreign_toplevel_handle_v1 *handle)
{
    ((struct toplevel *)data)->address = 0;
    ext_foreign_toplevel_handle_v1_destroy(handle);
}
static void done(void *data, struct ext_foreign_toplevel_handle_v1 *handle) { (void)data; (void)handle; }
static void property(void *data, struct ext_foreign_toplevel_handle_v1 *handle, const char *value)
{
    (void)data; (void)handle; (void)value;
}

static void identifier(void *data, struct ext_foreign_toplevel_handle_v1 *handle, const char *value)
{
    struct toplevel *window = data;
    free(window->identifier);
    window->identifier = strdup(value);
    (void)handle;
}

static const struct ext_foreign_toplevel_handle_v1_listener handle_listener = {
    .closed = closed, .done = done, .title = property, .app_id = property,
    .identifier = identifier,
};

static void toplevel(void *data, struct ext_foreign_toplevel_list_v1 *list,
                     struct ext_foreign_toplevel_handle_v1 *handle)
{
    struct toplevel *window = calloc(1, sizeof(*window));
    if (!window)
        exit(EXIT_FAILURE);
    window->next = state.windows;
    state.windows = window;
    ext_foreign_toplevel_handle_v1_add_listener(handle, &handle_listener, window);
    struct wl_proxy *mapping = wl_proxy_marshal_flags(state.mapper, 0, &mapping_handle, 1, 0, NULL, handle);
    static void (*listener[])(void) = {(void (*)(void))mapped, (void (*)(void))mapping_failed};
    wl_proxy_add_listener(mapping, listener, window);
    (void)data; (void)list;
}

static void finished(void *data, struct ext_foreign_toplevel_list_v1 *list) { (void)data; (void)list; }

static void global(void *data, struct wl_registry *registry, uint32_t name, const char *interface, uint32_t version)
{
    if (!strcmp(interface, mapping_manager.name))
        state.mapper = wl_registry_bind(registry, name, &mapping_manager, 1);
    else if (!strcmp(interface, ext_foreign_toplevel_list_v1_interface.name))
        state.list_name = name;
    (void)data; (void)version;
}

static void removed(void *data, struct wl_registry *registry, uint32_t name)
{
    (void)data; (void)registry; (void)name;
}

int main(int argc, char **argv)
{
    if (argc != 2)
        return EXIT_FAILURE;
    char *end;
    uint64_t address = strtoull(argv[1], &end, 16);
    if (!address || *end)
        return EXIT_FAILURE;

    struct wl_display *display = wl_display_connect(NULL);
    if (!display)
        return EXIT_FAILURE;
    struct wl_registry *registry = wl_display_get_registry(display);
    static const struct wl_registry_listener registry_listener = {global, removed};
    wl_registry_add_listener(registry, &registry_listener, NULL);
    if (wl_display_roundtrip(display) < 0 || !state.mapper || !state.list_name)
        return EXIT_FAILURE;
    struct ext_foreign_toplevel_list_v1 *list =
        wl_registry_bind(registry, state.list_name, &ext_foreign_toplevel_list_v1_interface, 1);
    static const struct ext_foreign_toplevel_list_v1_listener list_listener = {toplevel, finished};
    ext_foreign_toplevel_list_v1_add_listener(list, &list_listener, NULL);
    if (wl_display_roundtrip(display) < 0 || wl_display_roundtrip(display) < 0)
        return EXIT_FAILURE;
    int result = EXIT_FAILURE;
    for (struct toplevel *window = state.windows; window; window = window->next) {
        if (window->address == address && window->identifier) {
            puts(window->identifier);
            result = EXIT_SUCCESS;
            break;
        }
    }
    wl_display_disconnect(display);
    return result;
}
