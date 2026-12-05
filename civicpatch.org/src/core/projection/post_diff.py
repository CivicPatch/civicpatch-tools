"""What changed in a roster's posts: a person's role within one organization, and the role label
a post reads by. The projection diff's posts view, kept apart from `roster_diff`, which review
cards also read."""

from pydantic import BaseModel

from core.projection.facts import PostKey
from core.projection.people import Membership
from core.projection.roster import Roster


class RoleMove(BaseModel, frozen=True):
    before: str
    after: str


class RoleLabelChange(BaseModel, frozen=True):
    role_id: str
    before: str
    after: str


class PostChanges(BaseModel, frozen=True):
    role_moves: tuple[RoleMove, ...] = ()
    role_label_changes: tuple[RoleLabelChange, ...] = ()


def post_changes(before: Roster, after: Roster) -> PostChanges:
    return PostChanges(role_moves=_role_moves(before, after), role_label_changes=_role_label_changes(before, after))


def _role_moves(before: Roster, after: Roster) -> tuple[RoleMove, ...]:
    posts_after = {person.id: _posts_held(person.memberships) for person in after.people}
    moves = []
    for person in before.people:
        held_before = _posts_held(person.memberships)
        held_after = posts_after.get(person.id, frozenset())
        for left in held_before - held_after:
            for joined in held_after - held_before:
                if joined.organization_id == left.organization_id and joined.role_id != left.role_id:
                    moves.append(RoleMove(before=left.role_id, after=joined.role_id))
    return tuple(moves)


def _posts_held(memberships: tuple[Membership, ...]) -> frozenset[PostKey]:
    return frozenset(membership.post for membership in memberships)


def _role_label_changes(before: Roster, after: Roster) -> tuple[RoleLabelChange, ...]:
    role_labels_after = {post.key: post.role_label for post in after.posts}
    return tuple(
        RoleLabelChange(role_id=post.key.role_id, before=post.role_label, after=role_labels_after[post.key])
        for post in before.posts
        if post.key in role_labels_after and role_labels_after[post.key] != post.role_label
    )
