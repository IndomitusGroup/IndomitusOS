/* IndomitusOS: tidier Save and Open dialogs. Three things:
 *
 * 1. No surprise lists.
 *
 * GTK 3 completes file names in the name field of its file dialogs. When
 * another folder is clicked while there's a name in the field, it also drops
 * down a list of every file in that folder, on top of the dialog. (GTK 4 had
 * this too, until 2022: "filechooser: Prevent random completion popups".)
 *
 * This GTK module lets the list open only after typing in the field. GTK opens
 * it when it has finished reading the folder; for just that moment, the field
 * gets an empty list. In Save dialogs, typing a plain name doesn't open it
 * either: it's for a new file, so the existing ones are only in the way. It
 * still helps with typing a path. Only public functions are used, and if GTK changes the
 * parts known by name here, the module does nothing.
 *
 * 2. One name for the home folder. Home folders really live in /var/home, and
 * /home is a link to it. A program that asks for its folder gets the real
 * path, and then the dialog doesn't notice that it's showing the home folder,
 * and files show up twice under Recent, once under each name. It also spells out
 * the path from the very top: var, home, name. This puts /home in its place: for
 * the folder a dialog starts in, whoever chose it, for the ones it's sent to
 * later, and for the files under Recent. The same goes for Nemo, when another
 * program asks it to show a folder (a browser's "Show in folder").
 *
 * 3. Buttons at the bottom, as in Linux Mint. On Wayland, GTK always puts Save
 * and Cancel in the title bar, whatever the settings say; on X11 it doesn't.
 * Apps that ask for a title bar with buttons themselves still get one.
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
#include <gtk/gtk.h>
#include <glib/gstdio.h>
#include <gmodule.h>
#include <string.h>

#ifndef HOMES                       /* the test has its own */
#define HOMES "/home/"
#define REAL_HOMES "/var/home/"
#endif

#define SEEN "indomitusos-file-dialogs"
#define QUIET "indomitusos-file-dialogs-quiet"
#define EMPTY "indomitusos-file-dialogs-empty"
#define WAITING "indomitusos-file-dialogs-waiting"

static void
weak_ref_free (gpointer data)
{
    g_weak_ref_clear (data);
    g_free (data);
}

/* A list like this one, with nothing in it. */
static GtkTreeModel *
empty_list (GtkTreeModel *files)
{
    gint n = gtk_tree_model_get_n_columns (files);
    GType *types = g_new (GType, n);
    GtkListStore *empty;

    for (gint i = 0; i < n; i++)
        types[i] = gtk_tree_model_get_column_type (files, i);
    empty = gtk_list_store_newv (n, types);
    g_free (types);
    return GTK_TREE_MODEL (empty);
}

/* A folder was read: runs before GTK's own handler. */
static gboolean
before_loaded (GSignalInvocationHint *hint, guint n_values, const GValue *values, gpointer data)
{
    GObject *files = g_value_get_object (&values[0]);
    GWeakRef *quiet = g_object_get_data (files, QUIET);
    GtkEntryCompletion *completion = quiet ? g_weak_ref_get (quiet) : NULL;

    (void) hint;
    (void) n_values;
    (void) data;
    if (completion != NULL) {
        if (gtk_entry_completion_get_model (completion) == GTK_TREE_MODEL (files)) {
            GtkTreeModel *empty = empty_list (GTK_TREE_MODEL (files));

            gtk_entry_completion_set_model (completion, empty);
            g_object_set_data_full (files, EMPTY, empty, g_object_unref);
        }
        g_object_unref (completion);
    }
    return TRUE;    /* keep looking */
}

/* And this runs after it. */
static void
after_loaded (GObject *files, GError *error, GtkEntryCompletion *completion)
{
    gpointer empty = g_object_get_data (files, EMPTY);

    (void) error;
    /* GTK takes the list away itself when the folder couldn't be read. */
    if (empty != NULL && gtk_entry_completion_get_model (completion) == empty)
        gtk_entry_completion_set_model (completion, GTK_TREE_MODEL (files));
    g_object_set_data (files, QUIET, NULL);
    g_object_set_data (files, EMPTY, NULL);
}

static gboolean
is_for_saving (GtkFileChooser *chooser)
{
    GtkFileChooserAction action = gtk_file_chooser_get_action (chooser);

    return action == GTK_FILE_CHOOSER_ACTION_SAVE || action == GTK_FILE_CHOOSER_ACTION_CREATE_FOLDER;
}

/* The dialog went to another folder, and GTK has started to read it. */
static void
folder_changed (GtkFileChooser *chooser, GtkEntryCompletion *completion)
{
    static gboolean watching = FALSE;
    GtkTreeModel *files = gtk_entry_completion_get_model (completion);
    GWeakRef *quiet;
    guint loaded;

    (void) chooser;
    if (files == NULL || g_object_get_data (G_OBJECT (files), SEEN) != NULL)
        return;
    loaded = g_signal_lookup ("finished-loading", G_OBJECT_TYPE (files));
    if (loaded == 0)
        return;
    if (!watching)
        g_signal_add_emission_hook (loaded, 0, before_loaded, NULL, NULL);
    watching = TRUE;
    quiet = g_new0 (GWeakRef, 1);
    g_weak_ref_init (quiet, completion);
    g_object_set_data (G_OBJECT (files), SEEN, GINT_TO_POINTER (1));
    g_object_set_data_full (G_OBJECT (files), QUIET, quiet, weak_ref_free);
    g_signal_connect_object (files, "finished-loading", G_CALLBACK (after_loaded), completion, 0);
}

/* In a Save dialog, only a path gets the list. */
static void
name_changed (GtkEntry *entry, GtkEntryCompletion *completion)
{
    const gchar *text = gtk_entry_get_text (entry);

    gtk_entry_completion_set_popup_completion (completion, strchr (text, G_DIR_SEPARATOR) != NULL || text[0] == '~');
}

/* Typing asks for the list, also when the folder is still being read. */
static gboolean
key_pressed (GtkWidget *entry, GdkEvent *event, GtkEntryCompletion *completion)
{
    GtkTreeModel *files = gtk_entry_completion_get_model (completion);

    (void) entry;
    (void) event;
    if (files != NULL && gtk_entry_completion_get_popup_completion (completion))
        g_object_set_data (G_OBJECT (files), QUIET, NULL);
    return GDK_EVENT_PROPAGATE;
}

static gboolean
same_folder (const gchar *a, const gchar *b)
{
    GStatBuf x, y;

    return g_stat (a, &x) == 0 && g_stat (b, &y) == 0 && x.st_dev == y.st_dev && x.st_ino == y.st_ino;
}

/* GTK asks GLib for the folder to start in, and GLib believes PWD if it's the
 * right folder. A shell sets it, but not everything is started from one. */
static void
use_home_name (void)
{
    g_autofree gchar *here = g_get_current_dir ();
    g_autofree gchar *path = NULL;

    /* With a slash, since the home folder itself could be the end of it */
    if (!g_str_has_prefix (here, REAL_HOMES))
        return;
    path = g_strconcat (HOMES, here + strlen (REAL_HOMES), NULL);
    if (same_folder (here, path))
        g_setenv ("PWD", path, TRUE);
}

/* The same place under its usual name, or NULL if it has that already. */
static gchar *
usual_name (const gchar *path)
{
    g_autofree gchar *better = NULL;

    if (path == NULL || !g_str_has_prefix (path, REAL_HOMES))
        return NULL;
    better = g_strconcat (HOMES, path + strlen (REAL_HOMES), NULL);
    return same_folder (path, better) ? g_steal_pointer (&better) : NULL;
}

/* An app, or the last place it remembers, can send the dialog to the real path. */
static void
go_by_usual_name (GtkFileChooser *chooser)
{
    g_autofree gchar *folder = gtk_file_chooser_get_current_folder (chooser);
    g_autofree gchar *better = usual_name (folder);
    GSList *files;

    if (better == NULL)
        return;
    files = gtk_file_chooser_get_filenames (chooser);
    gtk_file_chooser_set_current_folder (chooser, better);
    /* In a Save dialog, this leaves the name as it is. Elsewhere, choose the
     * same files again. */
    if (!is_for_saving (chooser)) {
        for (GSList *l = files; l != NULL; l = l->next) {
            g_autofree gchar *file = usual_name (l->data);

            if (file != NULL && !g_str_equal (file, better))
                gtk_file_chooser_select_filename (chooser, file);
        }
    }
    g_slist_free_full (files, g_free);
}

static gboolean
go_soon (gpointer data)
{
    GWeakRef *ref = data;
    GtkFileChooser *chooser = g_weak_ref_get (ref);

    if (chooser != NULL) {
        g_object_set_data (G_OBJECT (chooser), WAITING, NULL);
        go_by_usual_name (chooser);
        g_object_unref (chooser);
    }
    return G_SOURCE_REMOVE;
}

/* The dialog was sent somewhere. A file that the app chose in advance isn't
 * selected until the folder has been read, so an Open dialog gets a moment. */
static void
check_name (GtkFileChooser *chooser)
{
    g_autofree gchar *folder = gtk_file_chooser_get_current_folder (chooser);
    g_autofree gchar *better = usual_name (folder);
    GWeakRef *ref;

    if (better == NULL || g_object_get_data (G_OBJECT (chooser), WAITING) != NULL)
        return;
    g_object_set_data (G_OBJECT (chooser), WAITING, GINT_TO_POINTER (1));
    ref = g_new0 (GWeakRef, 1);
    g_weak_ref_init (ref, chooser);
    /* Never from within the signal: GTK is still busy with the old folder. */
    g_timeout_add_full (G_PRIORITY_HIGH_IDLE, is_for_saving (chooser) ? 0 : 100, go_soon, ref, weak_ref_free);
}

static void
tidy_recent_files (void)
{
    GtkRecentManager *manager;
    GList *items;

    if (!same_folder (HOMES, REAL_HOMES))
        return;
    manager = gtk_recent_manager_get_default ();
    items = gtk_recent_manager_get_items (manager);
    for (GList *l = items; l != NULL; l = l->next) {
        const gchar *uri = gtk_recent_info_get_uri (l->data);
        g_autofree gchar *better = NULL;

        if (!g_str_has_prefix (uri, "file://" REAL_HOMES))
            continue;
        better = g_strconcat ("file://" HOMES, uri + strlen ("file://" REAL_HOMES), NULL);
        if (gtk_recent_manager_has_item (manager, better))
            gtk_recent_manager_remove_item (manager, uri, NULL);
        else
            gtk_recent_manager_move_item (manager, uri, better, NULL);
    }
    g_list_free_full (items, (GDestroyNotify) gtk_recent_info_unref);
}

/* Nemo shows a folder under the name it was given, and other programs give it
 * the real one. Every file Nemo hears about comes through these two. */
static GFile *(*file_for_path) (GVfs *vfs, const char *path);
static GFile *(*file_for_uri) (GVfs *vfs, const char *uri);

static GFile *
by_usual_name (GVfs *vfs, GFile *file)
{
    g_autofree gchar *path = g_file_is_native (file) ? g_file_get_path (file) : NULL;
    g_autofree gchar *better = usual_name (path);

    if (better == NULL)
        return file;
    g_object_unref (file);
    return file_for_path (vfs, better);
}

static GFile *
usual_file_for_path (GVfs *vfs, const char *path)
{
    return by_usual_name (vfs, file_for_path (vfs, path));
}

static GFile *
usual_file_for_uri (GVfs *vfs, const char *uri)
{
    return by_usual_name (vfs, file_for_uri (vfs, uri));
}

static void
use_usual_names_everywhere (void)
{
    GVfsClass *class = G_VFS_GET_CLASS (g_vfs_get_default ());

    if (class->get_file_for_path == NULL || class->get_file_for_uri == NULL)
        return;
    file_for_path = class->get_file_for_path;
    file_for_uri = class->get_file_for_uri;
    class->get_file_for_path = usual_file_for_path;
    class->get_file_for_uri = usual_file_for_uri;
}

/* Only a value set from within the program counts more than what GTK makes up
 * on Wayland. */
static void
buttons_at_the_bottom (GdkDisplay *display)
{
    GtkSettings *settings = gtk_settings_get_for_screen (gdk_display_get_default_screen (display));

    if (settings != NULL)
        g_object_set (settings, "gtk-dialogs-use-header", FALSE, NULL);
}

static void
display_opened (GdkDisplayManager *manager, GdkDisplay *display, gpointer data)
{
    (void) manager;
    (void) data;
    buttons_at_the_bottom (display);
}

/* The dialog's part that shows the files. The name field is in there too, or in
 * the title bar if that's where the buttons are. */
static GtkWidget *
chooser_of (GtkWidget *entry)
{
    GtkWidget *chooser = gtk_widget_get_ancestor (entry, GTK_TYPE_FILE_CHOOSER_WIDGET);
    GtkWidget *window = gtk_widget_get_toplevel (entry);

    if (chooser == NULL && GTK_IS_FILE_CHOOSER (window))
        chooser = window;       /* passes everything on */
    return chooser;
}

static gboolean
widget_shown (GSignalInvocationHint *hint, guint n_values, const GValue *values, gpointer data)
{
    GObject *widget = g_value_get_object (&values[0]);
    GtkEntryCompletion *completion;
    GtkWidget *chooser;

    (void) hint;
    (void) n_values;
    (void) data;
    if (GTK_IS_FILE_CHOOSER_WIDGET (widget)) {
        tidy_recent_files ();
        if (g_object_get_data (widget, SEEN) == NULL) {
            g_object_set_data (widget, SEEN, GINT_TO_POINTER (1));
            g_signal_connect (widget, "current-folder-changed", G_CALLBACK (check_name), NULL);
        }
        check_name (GTK_FILE_CHOOSER (widget));
        return TRUE;
    }
    /* The type is private to GTK, so it's only known by name. */
    if (!GTK_IS_ENTRY (widget) || !g_str_equal (G_OBJECT_TYPE_NAME (widget), "GtkFileChooserEntry")
        || g_object_get_data (widget, SEEN) != NULL)
        return TRUE;
    completion = gtk_entry_get_completion (GTK_ENTRY (widget));
    chooser = chooser_of (GTK_WIDGET (widget));
    if (completion == NULL || chooser == NULL)
        return TRUE;
    g_object_set_data (widget, SEEN, GINT_TO_POINTER (1));
    g_signal_connect_object (widget, "key-press-event", G_CALLBACK (key_pressed), completion, 0);
    g_signal_connect_object (chooser, "current-folder-changed", G_CALLBACK (folder_changed), completion, 0);
    if (is_for_saving (GTK_FILE_CHOOSER (chooser))) {
        g_signal_connect_object (widget, "changed", G_CALLBACK (name_changed), completion, 0);
        name_changed (GTK_ENTRY (widget), completion);
    }
    /* The app may have chosen a folder before showing the dialog. */
    folder_changed (GTK_FILE_CHOOSER (chooser), completion);
    return TRUE;
}

G_MODULE_EXPORT const gchar *
g_module_check_init (GModule *module)
{
    g_module_make_resident (module);
    return NULL;
}

G_MODULE_EXPORT void
gtk_module_init (gint *argc, gchar ***argv)
{
    static gboolean started = FALSE;
    GSList *displays;

    (void) argc;
    (void) argv;
    if (started)
        return;
    started = TRUE;
    use_home_name ();
    if (g_strcmp0 (g_get_prgname (), "nemo") == 0)
        use_usual_names_everywhere ();
    g_signal_connect (gdk_display_manager_get (), "display-opened", G_CALLBACK (display_opened), NULL);
    displays = gdk_display_manager_list_displays (gdk_display_manager_get ());
    for (GSList *l = displays; l != NULL; l = l->next)
        buttons_at_the_bottom (l->data);
    g_slist_free (displays);
    g_type_class_ref (GTK_TYPE_WIDGET);
    g_signal_add_emission_hook (g_signal_lookup ("map", GTK_TYPE_WIDGET), 0, widget_shown, NULL, NULL);
}
