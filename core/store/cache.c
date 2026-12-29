/* cache.c - what is kept on the disk only to be quick, and can be read again at any time: the list of apps
 * (listed.bin), what Discover found (discover.bin), the pictures (the folder icons) and the pages (the folder pages).
 *
 * Clearing it deletes the logs in the folder that all apps share as well (logs.c); those do not come back.
 * The repositories, the installed apps, the choices of the user and the versions kept to go back to are not part of it. */
#include "util/util.h"
#include "platform/platform.h"
#include "store/store.h"
#include "store/internal.h"

/* writes a file of the data folder, unless it is like that already: mostly nothing is new, and the disk is spared */
void cache_write(const char *name, const void *data, u32 n)
{
  char path[300];
  const u8 *a = data, *b;
  u8 *was;
  u32 size = 0, i = 0;
  data_path(path, sizeof path, name);
  b = was = pl_read_all(path, &size, n);
  if (was && size == n) while (i < n && a[i] == b[i]) i++;
  if ((!was || size != n || i < n) && pl_write_all(path, data, n)) pl_log("could not save %s", name);
  pl_free(was);
}

const char *store_cache_clear(void)
{
  char path[300];
  const char *why = 0;
  int bad, done = 0;
  pl_lock();
  if (job_busy()) why = "Wait for the current job to finish.";
  else if (discover_forget()) why = "Homebrew is looking for repositories. Try again in a moment.";
  else {
    done = 1;
    repos_forget();
    data_path(path, sizeof path, "listed.bin");
    bad = pl_exists(path) && pl_delete(path);
    data_path(path, sizeof path, "discover.bin");
    bad |= pl_exists(path) && pl_delete(path);
    data_path(path, sizeof path, "icons");
    bad |= pl_isdir(path) && pl_rmtree(path);
    data_path(path, sizeof path, "pages");
    bad |= pl_isdir(path) && pl_rmtree(path);
    if (bad) why = "Not everything could be deleted.";
    pl_log("the cache was cleared%s", bad ? ", but not all of it" : "");
  }
  pl_unlock();
  if (done) logs_clear();
  return why;
}
