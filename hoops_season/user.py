from dataclasses import dataclass, field

from .enums import Role

ADMIN_ROLES = {Role.DEVELOPER, Role.COMMISSIONER}


@dataclass
class User:
    email: str
    name: str
    roles: set[Role] = field(default_factory=set)
    team_id: int | None = None

    @property
    def is_new(self) -> bool:
        return not self.name or self.team_id is None

    @property
    def is_admin(self) -> bool:
        return not ADMIN_ROLES.isdisjoint(self.roles)
