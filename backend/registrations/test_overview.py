from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APIClient

from core.testing import make_event
from events.models import Event
from registrations.models import Registration
from registrations.test_participants_api import ParticipantBase, make_order

URL = "/api/v1/overview/"


class OverviewTests(ParticipantBase):
    def test_counts_are_scoped_to_the_users_organizations(self):
        _, regs = make_order(self.event, ["a@x.com", "b@x.com"])
        Registration.objects.filter(pk=regs[0].pk).update(checked_in_at=timezone.now())
        make_event(self.org, self.owner, name="Draft one", slug="draft-one")
        foreign = make_event(self.other, name="Foreign", slug="foreign")
        make_order(foreign, ["z@x.com"])

        d = self.as_user(self.viewer).get(URL).json()
        self.assertEqual(d["events"], {"total": 2, "published": 1, "draft": 1, "upcoming": 1})
        self.assertEqual((d["registrations"]["total"], d["registrations"]["checked_in"]), (2, 1))

        theirs = self.as_user(self.outsider).get(URL).json()
        self.assertEqual((theirs["events"]["total"], theirs["registrations"]["total"]), (1, 1))

    def test_last_30_days_series(self):
        _, regs = make_order(self.event, ["a@x.com", "b@x.com", "c@x.com"])
        Registration.objects.filter(pk=regs[0].pk).update(created_at=timezone.now() - timedelta(days=5))
        Registration.objects.filter(pk=regs[1].pk).update(created_at=timezone.now() - timedelta(days=45))  # outside the window
        d = self.as_user(self.owner).get(URL + "?tz=Africa/Nairobi").json()
        series = d["registrations"]["per_day"]
        self.assertEqual(len(series), 30)
        self.assertEqual(d["timezone"], "Africa/Nairobi")
        self.assertEqual(sum(p["count"] for p in series), 2)
        self.assertEqual(d["registrations"]["last_30_days"], 2)
        self.assertEqual(d["registrations"]["total"], 3)  # the old registration still counts in the total

    def test_bad_time_zones_fall_back_to_utc(self):
        for bad in ("Not/AZone", "../etc/passwd", ""):
            r = self.as_user(self.owner).get(URL, {"tz": bad})
            self.assertEqual((r.status_code, r.json()["timezone"]), (200, "UTC"))

    def test_upcoming_and_popular_lists(self):
        now = timezone.now()
        soon = make_event(self.org, self.owner, name="Soon", slug="soon", starts_at=now + timedelta(days=1), ends_at=now + timedelta(days=2))
        ended = make_event(self.org, self.owner, name="Ended", slug="ended", starts_at=now - timedelta(days=3), ends_at=now - timedelta(days=2))
        make_event(self.org, self.owner, name="Draft", slug="draft-x")  # drafts are never "upcoming"
        Event.objects.filter(pk__in=[soon.pk, ended.pk]).update(status="published")
        make_order(self.event, ["a@x.com", "b@x.com"])
        make_order(soon, ["c@x.com"])

        d = self.as_user(self.owner).get(URL).json()
        self.assertEqual([e["name"] for e in d["upcoming"]], ["Soon", "Launch Night"])
        self.assertEqual(d["upcoming"][0]["capacity"], 100)
        self.assertEqual([p["name"] for p in d["popular"]], ["Launch Night", "Soon"])  # only events with registrations
        self.assertEqual(d["events"]["upcoming"], 2)

    def test_requires_login(self):
        self.assertIn(APIClient().get(URL).status_code, (401, 403))
