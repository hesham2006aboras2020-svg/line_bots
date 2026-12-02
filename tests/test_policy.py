import unittest

from line_guard.models import ActorRole, DecisionAction, EventType, GroupEvent
from line_guard.policy import GuardPolicy, evaluate_event


class PolicyTests(unittest.TestCase):
    def make_event(self, **overrides):
        values = {
            "event_id": "evt-1",
            "group_id": "group-1",
            "event_type": EventType.MEMBER_INVITED,
            "actor_id": "user-unknown",
            "actor_role": ActorRole.MEMBER,
        }
        values.update(overrides)
        return GroupEvent(**values)

    def test_untrusted_member_invite_alerts(self):
        result = evaluate_event(self.make_event(), GuardPolicy())
        self.assertEqual(result.action, DecisionAction.ALERT)

    def test_trusted_actor_is_allowed(self):
        policy = GuardPolicy(trusted_actor_ids=frozenset({"user-unknown"}))
        result = evaluate_event(self.make_event(), policy)
        self.assertEqual(result.action, DecisionAction.ALLOW)

    def test_unprotected_group_is_ignored(self):
        policy = GuardPolicy(protected_group_ids=frozenset({"another-group"}))
        result = evaluate_event(self.make_event(), policy)
        self.assertEqual(result.action, DecisionAction.IGNORE)

    def test_unknown_actor_role_is_reviewed(self):
        event = self.make_event(
            event_type=EventType.MEMBER_JOINED,
            actor_role=ActorRole.UNKNOWN,
        )
        result = evaluate_event(event, GuardPolicy())
        self.assertEqual(result.action, DecisionAction.REVIEW)


if __name__ == "__main__":
    unittest.main()
