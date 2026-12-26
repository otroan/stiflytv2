"""Settings, read from environment variables prefixed STIFLYT2_ or a .env file."""
from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """What is secret (a password, a key) is left out where the settings are shown: a test that fails, or an error
    that is logged, shows them whole."""
    model_config = SettingsConfigDict(env_prefix="STIFLYT2_", env_file=".env", extra="ignore")

    # libpq connection strings. The importer connects as stiflyt2_import, which
    # has no rights in core or history.
    import_dsn: str = "dbname=stiflyt2 user=stiflyt2_import"
    # The API reads source_index as stiflyt2_api, which cannot see source_raw.
    api_dsn: str = "dbname=stiflyt2 user=stiflyt2_api"
    # Who is recorded as the author of changes to owned data. While this is
    # empty the API accepts no changes at all.
    editor: str = ""
    # Who made it, as the About page says (`stiflyt2.api.about`): set on the server, not in the code.
    about_made_by: str = ""
    # Sign-in with Google, as v1 has it. With a client id set, nobody gets in without signing
    # in and being listed in access.person, and `editor` above is not used. Without one, the
    # service answers only on localhost, as the one editor named above.
    google_client_id: str = ""
    google_client_secret: str = Field("", repr=False)
    session_secret: str = Field("", repr=False)     # signs the session cookie; changing it signs everybody out
    public_url: str = ""                    # e.g. https://stiflyt2.example.org: where Google sends people back
    # Sign-in for an assistant (`stiflyt2.oauth`): an assistant's client sends its person here to sign in and say
    # that it may work as them. A client says who it is by the address of its own description of itself; only one
    # at a host named here is let ask (several: with commas between). Claude's clients are all at claude.ai.
    oauth_client_hosts: str = "claude.ai"
    oauth_access_seconds: int = 3600        # how long the token a connection works with holds, before it gets the next
    oauth_refresh_days: int = 90            # how long a connection that is not used stays one
    # Whose routes the page shows to begin with: the areas list and the report can be narrowed to
    # what one maintainer looks after, and this is the one chosen until a person chooses otherwise.
    home_maintainer: str = "DNT | DNT Oslo og omegn"
    # Set where this service is a practice copy, to the day the copy was made (2026-11-30): a database of its own,
    # made from the real one, to try things in. The pages and an assistant are told so, and say so.
    practice: str = ""
    # A practice copy takes the real service's word for who is asking: this is the word they share, given to the
    # copy when it is started. The real service reads it from the file `key` in practice_dir, where there is a
    # copy, and sends what practising people ask on to practice_upstream (`stiflyt2.practice`).
    practice_key: str = Field("", repr=False)
    practice_dir: Path = Path("var/practice")
    practice_upstream: str = "http://127.0.0.1:8110"
    data_dir: Path = Path("var/raw")
    # Photos, each kept once by the digest of its file, with a smaller copy to show and a thumbnail. Not in the
    # nightly copies of the database: their copy off the server is the bucket below (`stiflyt2.filestore`).
    photos_dir: Path = Path("var/photos")
    # GPX tracks as they came, each kept once by the digest of its file. What the tracks are (their points, heights
    # and times) is in the database; the files go to the bucket too.
    tracks_dir: Path = Path("var/tracks")
    # The guidebooks the routes were described in (the feature `books`): a scan of each edition, as a PDF. Kept on
    # this disk, to take pages from; the bucket has the copy off the server.
    books_dir: Path = Path("var/books")
    # The files reports were written as (PDF, Word, spreadsheets), each kept once by the digest of its file. With a
    # bucket set up they are taken off this disk once the bucket has them, and fetched from there by a link.
    documents_dir: Path = Path("var/documents")
    # A heartbeat for a service outside that says when it stops coming (healthchecks.io and the like): the address,
    # to which the job's name is added (`<address>/<job>`, and `/fail` after it when the job failed). Unset: none sent.
    heartbeat_url: str = ""
    # DNT's trail base for others (`stiflyt2.trailbase`): the files made every night, a directory for each day.
    trailbase_dir: Path = Path("var/trailbase")
    # What Garmin Connect gives a person who has signed in there from the command line, to fetch their tracks
    # with later (`stiflyt2.garmin`): a directory for each, as good as their password. On this disk only.
    garmin_dir: Path = Path("var/garmin")
    # Kartverket's topographic map, a tile at a time, for the field page's map on the phones (`stiflyt2.basemap`).
    basemap_dir: Path = Path("var/basemap")
    # A bucket (object storage that speaks S3) for the files people add. With none (s3_bucket empty), everything
    # stays on this disk. With one, the disk is a shelf and a cache: original photos are taken off it once the
    # bucket has them; the copies to show stay up to files_cache_bytes together; thumbnails and tracks stay.
    s3_endpoint: str = ""                   # e.g. https://hel1.your-objectstorage.com
    s3_bucket: str = ""
    s3_access_key: str = Field("", repr=False)
    s3_secret_key: str = Field("", repr=False)
    s3_region: str = ""                     # the first word of the endpoint's name where empty (hel1)
    s3_prefix: str = ""                     # put before every name in the bucket, e.g. "stiflyt2/"
    s3_addressing: str = "virtual"          # how the bucket is named in an address: virtual (bucket.host) or path
    s3_link_seconds: int = 300              # how long a link to an original photo in the bucket holds
    files_cache_bytes: int = 2_000_000_000  # the copies of photos to show that stay on this disk, together
    # The content security policy every answer is sent with (`api/limits.py`): what a page may load and run.
    # "enforce" holds the pages to it; "report" lets them do what they do, and a page tells what the policy would
    # have stopped as a fault in it (`watchFaults` in common.js); "off" sends none.
    csp: str = "report"
    user_agent: str = "stiflyt2-importer/0.1 (DNT route maintenance)"
    # A delivery in which more than this share of a layer's features changed is refused.
    max_churn: float = 0.5
    # Original files are kept for this many of the newest snapshots per source
    # and scope; the database keeps every version regardless. 0 keeps all files.
    keep_artifacts: int = 14
    # Where what the page warns of (a night that went wrong) is sent, after the nightly jobs: by e-mail through
    # an SMTP server (port 465: TLS from the start; otherwise STARTTLS), and/or as a POST of plain text to a web
    # address (a push service such as an ntfy topic). Neither set: nothing is sent, the page still says it.
    alert_to: str = ""
    alert_from: str = ""
    alert_url: str = Field("", repr=False)      # an address that whoever knows it can post to
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = Field("", repr=False)
    # Kartverket's Matrikkel API, for who owns a property (the feature `landowners`): an account granted DNT on
    # application. The names v1 uses are read too.
    matrikkel_username: str = Field("", validation_alias=AliasChoices("STIFLYT2_MATRIKKEL_USERNAME", "MATRIKKEL_USERNAME"))
    matrikkel_password: str = Field("", repr=False, validation_alias=AliasChoices("STIFLYT2_MATRIKKEL_PASSWORD", "MATRIKKEL_PASSWORD"))
    matrikkel_url: str = "https://www.matrikkel.no/matrikkelapi/wsapi/v1"


settings = Settings()
