# Photos

Photos from the routes. Part of the reference to Stiflyt v2; the overview is the [README](../../README.md).

## Photos: a feature of its own

Photos from the routes, for those who are signed in and have the feature
`photos`; adding and changing them needs the editor or operations role as
well. They are never shown to anyone who is not signed in.

On the front page a photo is a blue point on the map where it was taken; a
click shows it large, with what it shows, when it was taken and by whom,
the photos before and after, "Show where", "Move it", the file as it came,
and "Take it away" (Undo brings it back). A route lists the photos taken
within 75 m of it, an issue those that show it, each with "Add photos".
Where a photo was taken is the camera's position; one with none is placed
where it was added from (the issue), or waits to be placed by a click on the
map ("… photos wait to be placed", among the issues). JPEG, PNG, HEIC from
an iPhone, and WebP, up to 40 MB.

Each photo is kept once, by the SHA-256 digest of its file (the same file
added twice is the one already there): the file as it came, a copy 1600 px
long to show and a square thumbnail, both turned upright and without the
camera's data. What is known of it is in `ops.photo` (import migration
`0019`). A photo keeps its own position, as the camera had it, and is not
hung on the stretches.

### Where the files are

On the server's disk (`settings.photos_dir`, `var/photos/`), always first:
adding a photo waits for nothing else. With no bucket set up that is all,
and **the files are then in no copy off the server**.

Where a bucket is set up (object storage that speaks S3; the settings
`s3_*`, see [development and setup](development.md)), the disk is a shelf and
a cache and the bucket is the store (`stiflyt2/filestore.py`):

| | On the disk | In the bucket |
|---|---|---|
| The file as it came | until the bucket has it whole, then taken off | always |
| The copy to show (1600 px) | up to `files_cache_bytes` together (2 GB); the least recently shown go first, and come back when asked for | always |
| The thumbnail | always | always |

A photo's files are pushed to the bucket right after it was added, and
whatever waits is pushed every night. The bucket is private. The page asks
the tool for a photo as before, and the tool checks who asks: a thumbnail and
a copy to show are sent from the disk (fetched from the bucket first where
they are not there); the file as it came is answered with the way to it in
the bucket (307), a link that holds for five minutes (`s3_link_seconds`).
While the bucket does not answer, photos are added as always and wait on the
disk, what is on the disk is shown, and only the files as they came that
have gone to the bucket cannot be fetched.

Every night (`deploy/backup-nightly.sh`, `stiflyt2 files nightly`) what
waits is pushed, the disk tidied, the newest copies of the database put in
the bucket too (`backups/`, the newest 14 of each kind), and it is checked
that every photo and track the database says is kept has its files in the
bucket: where not, the page warns and the alert is sent, as for the other
nightly jobs.

Over the API: `GET /api/v1/photos?area=|route=|entry=|unplaced=true`,
`POST /api/v1/photos` with the file as the body and `lon`, `lat`, `entry`,
`caption`, `area` in the query, `GET /api/v1/photos/{id}/thumb|1600|original`,
`PATCH` (`caption`, `lon`/`lat`, `entry`) and `DELETE` on one. An assistant
has `route_photos`.

## How old

Nothing is deleted for its age (decided 2026-12-23). Above the photos of an area, and so on the map and on a
route, one chooses to see all of them, or those taken in the last 5, 3 or 1 years (by when they were taken, else
when they were added); the choice is one's own, kept in the browser, and holds for the tracks too.
