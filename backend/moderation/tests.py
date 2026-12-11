from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from posts.models import Comment, Post

from .models import BanListUser, ModerationLog, Report


User = get_user_model()


class ReportModelTest(TestCase):
    def setUp(self):
        self.reporter = User.objects.create_user(
            username="reporter",
            email="reporter@example.com",
            password="test-password",
        )
        self.author = User.objects.create_user(
            username="reportauthor",
            email="reportauthor@example.com",
            password="test-password",
        )
        self.post = Post.objects.create(
            author=self.author,
            content="Reported post content",
        )

    def test_post_report_defaults_and_save_snapshot(self):
        report = Report.objects.create(
            reporter=self.reporter,
            post=self.post,
            reason="Spam",
        )

        self.assertEqual(report.status, Report.Status.OPEN)
        self.assertEqual(report.target_type, Report.TargetType.POST)
        self.assertEqual(report.target_author, self.author)
        self.assertEqual(report.target_content, "Reported post content")
        self.assertIsNotNone(report.created_at)

    def test_comment_report_defaults_and_save_snapshot(self):
        comment = Comment.objects.create(
            post=self.post,
            author=self.author,
            content="Reported comment content",
        )
        report = Report.objects.create(
            reporter=self.reporter,
            comment=comment,
            reason="Harassment",
        )

        self.assertEqual(report.target_type, Report.TargetType.COMMENT)
        self.assertEqual(report.post, self.post)
        self.assertEqual(report.target_author, self.author)
        self.assertEqual(report.target_content, "Reported comment content")

    def test_profile_report_save_snapshot(self):
        report = Report.objects.create(
            reporter=self.reporter,
            target_author=self.author,
            target_type=Report.TargetType.PROFILE,
            reason="Inappropriate profile",
        )

        self.assertEqual(report.target_type, Report.TargetType.PROFILE)
        self.assertIn("@reportauthor", report.target_content)

    def test_report_string_representation(self):
        report = Report.objects.create(
            reporter=self.reporter,
            post=self.post,
            reason="Spam",
        )

        self.assertEqual(str(report), f"Report #{report.pk} on post (Open)")

    def test_user_cannot_report_own_post(self):
        report = Report(
            reporter=self.author,
            post=self.post,
            reason="Own content",
        )

        with self.assertRaises(ValidationError):
            report.full_clean()

    def test_profile_report_requires_reported_user(self):
        report = Report(
            reporter=self.reporter,
            target_type=Report.TargetType.PROFILE,
            reason="Profile issue",
        )

        with self.assertRaises(ValidationError):
            report.full_clean()

    def test_user_cannot_report_own_profile(self):
        report = Report(
            reporter=self.author,
            target_author=self.author,
            target_type=Report.TargetType.PROFILE,
            reason="Own profile",
        )

        with self.assertRaises(ValidationError):
            report.full_clean()

    def test_report_needs_post_or_comment_when_not_profile(self):
        report = Report(
            reporter=self.reporter,
            target_type=Report.TargetType.POST,
            reason="Missing target",
        )

        with self.assertRaises(ValidationError):
            report.full_clean()

    def test_comment_must_belong_to_supplied_post(self):
        comment = Comment.objects.create(
            post=self.post,
            author=self.author,
            content="Comment",
        )
        other_post = Post.objects.create(
            author=self.author,
            content="Different post",
        )
        report = Report(
            reporter=self.reporter,
            post=other_post,
            comment=comment,
            reason="Mismatch",
        )

        with self.assertRaises(ValidationError):
            report.full_clean()

    def test_duplicate_open_post_report_is_rejected(self):
        Report.objects.create(
            reporter=self.reporter,
            post=self.post,
            reason="First report",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Report.objects.create(
                    reporter=self.reporter,
                    post=self.post,
                    reason="Duplicate report",
                )

    def test_closed_post_report_can_be_reported_again(self):
        report = Report.objects.create(
            reporter=self.reporter,
            post=self.post,
            reason="First report",
        )
        report.status = Report.Status.CLOSED
        report.save()

        second_report = Report.objects.create(
            reporter=self.reporter,
            post=self.post,
            reason="Second report",
        )

        self.assertEqual(second_report.status, Report.Status.OPEN)

    def test_reporter_cannot_be_deactivated(self):
        self.reporter.is_active = False
        self.reporter.save()
        report = Report(
            reporter=self.reporter,
            post=self.post,
            reason="Inactive reporter",
        )

        with self.assertRaises(ValidationError):
            report.full_clean()


class ModerationLogModelTest(TestCase):
    def setUp(self):
        self.moderator = User.objects.create_user(
            username="moderator",
            email="moderator@example.com",
            password="test-password",
        )
        self.target = User.objects.create_user(
            username="targetuser",
            email="target@example.com",
            password="test-password",
        )

    def test_moderation_log_defaults(self):
        log = ModerationLog.objects.create(
            moderator=self.moderator,
            action=ModerationLog.Action.DISMISS,
            target_author=self.target,
        )

        self.assertEqual(log.source, ModerationLog.Source.APP)
        self.assertEqual(log.reports_closed, 0)
        self.assertFalse(log.via_reports)
        self.assertIsNotNone(log.created_at)

    def test_via_reports_property(self):
        log = ModerationLog.objects.create(
            moderator=self.moderator,
            action=ModerationLog.Action.REMOVE_POST,
            reports_closed=3,
        )

        self.assertTrue(log.via_reports)

    def test_moderation_log_string_with_moderator(self):
        log = ModerationLog.objects.create(
            moderator=self.moderator,
            action=ModerationLog.Action.REMOVE_POST,
        )

        self.assertEqual(str(log), "moderator: Removed post")

    def test_moderation_log_string_when_moderator_was_deleted(self):
        log = ModerationLog.objects.create(
            action=ModerationLog.Action.DISMISS,
        )

        self.assertEqual(str(log), "deleted user: Dismissed reports")

    def test_moderation_logs_are_ordered_newest_first(self):
        older = ModerationLog.objects.create(
            moderator=self.moderator,
            action=ModerationLog.Action.DISMISS,
        )
        newer = ModerationLog.objects.create(
            moderator=self.moderator,
            action=ModerationLog.Action.REMOVE_POST,
        )

        logs = list(ModerationLog.objects.all())

        self.assertEqual(logs[0], newer)
        self.assertEqual(logs[1], older)

    def test_deleted_moderator_keeps_moderation_log(self):
        log = ModerationLog.objects.create(
            moderator=self.moderator,
            action=ModerationLog.Action.REMOVE_COMMENT,
        )

        self.moderator.delete()
        log.refresh_from_db()

        self.assertIsNone(log.moderator)


class BanListUserModelTest(TestCase):
    def test_ban_list_is_a_proxy_model(self):
        self.assertTrue(BanListUser._meta.proxy)

    def test_ban_list_uses_user_model_data(self):
        User.objects.create_user(
            username="banneduser",
            email="banned@example.com",
            password="test-password",
            is_active=False,
        )

        banned = BanListUser.objects.get(username="banneduser")

        self.assertFalse(banned.is_active)
        self.assertTrue(isinstance(banned, User))
