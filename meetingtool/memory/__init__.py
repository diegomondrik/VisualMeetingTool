"""What a project remembers of its meetings (WI-3.0.0-7, the 3.0.0
proposal's part D).

- records: the findings (rules, requirements, facts and questions without an
  answer), what the person decided of each one, and the contradictions among
  them. They are kept in the project's memory folder.
- finding: asks a model for a meeting's findings and checks every one against
  what was said.
- requirements: the project's requirements document, in Word and with no AI.

A finding counts for nothing until a person says so, and which of two
contradicting data holds is always the person's to say.
"""

from meetingtool import texts


class MemoryFailure(texts.Failure):
    """Something of the project's memory that cannot be done; nothing was changed."""
