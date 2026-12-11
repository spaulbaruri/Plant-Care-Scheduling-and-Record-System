"""Custom exceptions used across the plant care backend."""


class PlantCareError(Exception):
    """Base error for plant care operations."""


class ValidationError(PlantCareError):
    """Raised when a field value fails input checks."""

    def __init__(self, field: str, value: object, reason: str) -> None:
        self.field = field
        self.value = value
        self.reason = reason
        super().__init__(f"Invalid '{field}' ({value!r}): {reason}")


class RecordNotFoundError(PlantCareError):
    """Raised when a plant or log ID cannot be found."""

    def __init__(self, entity: str, identifier: str) -> None:
        self.entity = entity
        self.identifier = identifier
        super().__init__(f"{entity} '{identifier}' was not found.")


class DuplicateRecordError(PlantCareError):
    """Raised when trying to add a record with an ID that is already taken."""

    def __init__(self, entity: str, identifier: str) -> None:
        self.entity = entity
        self.identifier = identifier
        super().__init__(f"{entity} '{identifier}' already exists. Pick a different ID.")


class StorageError(PlantCareError):
    """Raised when reading or writing local data files fails."""


class DataImportError(PlantCareError):
    """Raised when an imported CSV file is missing, empty, or unreadable."""
