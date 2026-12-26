"""What the tool refuses with. Each says why in a sentence, for a person or an assistant to read: the pages show it,
the service answers with it (`api/app.py`: 404, 409 and 422 by kind), and an assistant is told it as it is.

Here since F7 of the review; they were `domain.places`', where they were first needed."""


class NotFound(Exception):
    """What was asked about is not there: no such route, place, stretch, sign or issue."""


class Conflict(Exception):
    """The change does not fit the current state: already adopted, or edited by someone else."""


class Invalid(Exception):
    """What was asked cannot be done as it was asked."""


class Unavailable(Exception):
    """A service outside did not answer, or not as it should (F3): Kartverket's heights and terrain, the property
    register, UT.no, Garmin Connect, the bucket. Each has its own kind of this, which says which it was."""
