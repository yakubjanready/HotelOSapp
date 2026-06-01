"""Staff class hierarchy for HotelOS.

This module demonstrates two OOP pillars:

* **Inheritance** — :class:`Receptionist`, :class:`Cleaner`, and
  :class:`Technician` all derive from the abstract :class:`Staff` base.
* **Polymorphism** — every subclass overrides :meth:`Staff.role` and
  :meth:`Staff.describe_duty`, so the same call on a mixed list of staff yields
  behaviour specific to each role (see :func:`describe_duties`).
"""

import abc

from common.constants import (
    ROLE_CLEANER,
    ROLE_RECEPTIONIST,
    ROLE_TECHNICIAN,
)


class Staff(abc.ABC):
    """Abstract base for any hotel employee.

    Subclasses must define their :meth:`role` and :meth:`describe_duty`; the
    base provides the shared identity fields and a common ``__repr__``.
    """

    def __init__(self, staff_id, name):
        self.staff_id = staff_id
        self.name = name

    @abc.abstractmethod
    def role(self):
        """Return the staff member's role identifier (a string constant)."""

    @abc.abstractmethod
    def describe_duty(self):
        """Return a human-readable description of this role's main duty."""

    def __repr__(self):
        return f"{type(self).__name__}(staff_id={self.staff_id!r}, name={self.name!r})"


class Receptionist(Staff):
    """Front-desk employee handling guest check-in and check-out."""

    def role(self):
        """Return the receptionist role identifier."""
        return ROLE_RECEPTIONIST

    def describe_duty(self):
        """Describe the receptionist's primary duty."""
        return f"{self.name} greets guests and manages check-in and check-out."


class Cleaner(Staff):
    """Housekeeping employee responsible for cleaning rooms."""

    def role(self):
        """Return the cleaner role identifier."""
        return ROLE_CLEANER

    def describe_duty(self):
        """Describe the cleaner's primary duty."""
        return f"{self.name} cleans rooms and updates their housekeeping status."


class Technician(Staff):
    """Maintenance employee who resolves room maintenance requests."""

    def __init__(self, staff_id, name, is_available=True):
        super().__init__(staff_id, name)
        self.is_available = is_available

    def role(self):
        """Return the technician role identifier."""
        return ROLE_TECHNICIAN

    def describe_duty(self):
        """Describe the technician's duty, including current availability."""
        availability = "available" if self.is_available else "busy"
        return f"{self.name} fixes maintenance issues (currently {availability})."


def describe_duties(staff_members):
    """Call ``describe_duty`` on each staff member, returning the descriptions.

    Iterating a heterogeneous list and invoking the same method on every item —
    each dispatching to its own override — is the textbook polymorphism example.
    """
    return [member.describe_duty() for member in staff_members]


def main():
    """Demonstrate polymorphism over a mixed list of staff objects."""
    team = [
        Receptionist("R1", "Alice"),
        Cleaner("C1", "Bob"),
        Technician("T1", "Carol", is_available=False),
    ]
    for description in describe_duties(team):
        print(description)


if __name__ == "__main__":
    main()
