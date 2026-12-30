# Shared discovery cache

The SQLite database now stores completed, shared website matches separately
from visitor-owned analysis jobs. The schema migrates automatically to version 5
when the server starts. The browser and server use analysis protocol 7.

* Canonical video URLs reuse completed results across visitors. YouTube short,
  watch and youtu.be forms resolve to the same key. Tracking parameters on
  supported social links are discarded by the existing URL parser.
* Screenshots reuse exact file hashes. Resized or re-encoded screenshots can
  reuse a result when local OCR text matches and visual hashes and color
  signatures are very close. This is conservative image matching, and it can
  miss related screenshots. Without local OCR or ffmpeg, only exact file
  matching is available.
* Searching an exact previously shared app name can return its website when
  the name is unambiguous. Different screenshots of the same app may still
  require analysis.
* A screenshot or video attached to a source link can populate the link cache.
  The result is labelled as a user-linked upload because the association with
  the original video has not been independently verified.
* The sharing checkbox is enabled by default and can be turned off. Only
  completed identified website matches are shared. Raw files, captions,
  original evidence, visitor IDs and private job IDs are not copied into the
  shared cache. Shared input fingerprints and website names remain in SQLite.
  The existing private job retention policy still applies to private jobs.
* Shared entries expire after seven days. Catalogue links are checked against
  the current registry on reuse. Unresolved suggestions are never cached.
  Site-name/title matches retain their original, limited verification status.

Stop the old server and start ./Launch.command. No manual database creation is
needed. All users must access the same running server and persistent SQLite
database. Separate local installations do not share a database. Multiple
server instances require a shared database deployment before this can work
across instances.
