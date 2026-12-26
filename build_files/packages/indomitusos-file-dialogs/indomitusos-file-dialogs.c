/* IndomitusOS: no surprise lists in Save and Open dialogs.
 *
 * GTK 3 completes file names in the name field of its file dialogs. When
 * another folder is clicked while there's a name in the field, it also drops
 * down a list of every file in that folder, on top of the dialog. (GTK 4 had
 * this too, until 2022: "filechooser: Prevent random completion popups".)
 *
 * This GTK module lets the list open only after typing in the field. GTK opens
 * it when it has finished reading the folder; for just that moment, the field
 * gets an empty list. Only public functions are used, and if GTK changes the
 * parts known by name here, the module does nothing.
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 */
#include <gtk/gtk.h>
#include <gmodule.h>

#define SEEN "indomitusos-file-dialogs"
#define QUIET "indomitusos-file-dialogs-quiet"
#define EMPTY "indomitusos-file-dialogs-empty"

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

/* Typing asks for the list, also when the folder is still being read. */
static gboolean
key_pressed (GtkWidget *entry, GdkEvent *event, GtkEntryCompletion *completion)
{
    GtkTreeModel *files = gtk_entry_completion_get_model (completion);

    (void) entry;
    (void) event;
    if (files != NULL)
        g_object_set_data (G_OBJECT (files), QUIET, NULL);
    return GDK_EVENT_PROPAGATE;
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
    /* The type is private to GTK, so it's only known by name. */
    if (!GTK_IS_ENTRY (widget) || !g_str_equal (G_OBJECT_TYPE_NAME (widget), "GtkFileChooserEntry")
        || g_object_get_data (widget, SEEN) != NULL)
        return TRUE;
    completion = gtk_entry_get_completion (GTK_ENTRY (widget));
    chooser = gtk_widget_get_ancestor (GTK_WIDGET (widget), GTK_TYPE_FILE_CHOOSER_WIDGET);
    if (completion == NULL || chooser == NULL)
        return TRUE;
    g_object_set_data (widget, SEEN, GINT_TO_POINTER (1));
    g_signal_connect_object (widget, "key-press-event", G_CALLBACK (key_pressed), completion, 0);
    g_signal_connect_object (chooser, "current-folder-changed", G_CALLBACK (folder_changed), completion, 0);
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

    (void) argc;
    (void) argv;
    if (started)
        return;
    started = TRUE;
    g_type_class_ref (GTK_TYPE_WIDGET);
    g_signal_add_emission_hook (g_signal_lookup ("map", GTK_TYPE_WIDGET), 0, widget_shown, NULL, NULL);
}
