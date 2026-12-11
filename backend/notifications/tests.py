from django.contrib.auth import get_user_model
from django.test import TestCase

from posts.models import Comment, Post

from .models import Notification


User = get_user_model()


class NotificationModelTest(TestCase):
    def setUp(self):
        self.recipient = User.objects.create_user(
            username="recipient",
            email="recipient@example.com",
            password="test-password",
        )
        self.actor = User.objects.create_user(
            username="actor",
            email="actor@example.com",
            password="test-password",
        )

    def test_notification_can_be_created_with_defaults(self):
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            type=Notification.Type.FOLLOW,
        )

        self.assertEqual(notification.recipient, self.recipient)
        self.assertEqual(notification.actor, self.actor)
        self.assertEqual(notification.type, Notification.Type.FOLLOW)
        self.assertFalse(notification.read)
        self.assertIsNotNone(notification.created_at)
        self.assertEqual(notification.mod_action, "")
        self.assertEqual(notification.message, "")
        self.assertEqual(notification.content_preview, "")

    def test_actor_can_be_null_for_moderation_notification(self):
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=None,
            type=Notification.Type.CONTENT_REMOVED,
            mod_action="post_remove",
            message="We removed this post.",
            content_preview="Removed content preview",
        )

        self.assertIsNone(notification.actor)
        self.assertEqual(notification.mod_action, "post_remove")
        self.assertEqual(notification.message, "We removed this post.")
        self.assertEqual(notification.content_preview, "Removed content preview")

    def test_notification_can_reference_post(self):
        post = Post.objects.create(author=self.recipient, content="A post")
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            type=Notification.Type.LIKE,
            post=post,
        )

        self.assertEqual(notification.post, post)

    def test_notification_can_reference_comment(self):
        post = Post.objects.create(author=self.recipient, content="A post")
        comment = Comment.objects.create(
            post=post,
            author=self.actor,
            content="A comment",
        )
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            type=Notification.Type.COMMENT,
            post=post,
            comment=comment,
        )

        self.assertEqual(notification.post, post)
        self.assertEqual(notification.comment, comment)

    def test_notification_is_read_flag_can_be_updated(self):
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            type=Notification.Type.FOLLOW_REQUEST,
        )

        notification.read = True
        notification.save()
        notification.refresh_from_db()

        self.assertTrue(notification.read)

    def test_notifications_are_ordered_newest_first(self):
        older = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            type=Notification.Type.FOLLOW,
        )
        newer = Notification.objects.create(
            recipient=self.recipient,
            actor=None,
            type=Notification.Type.CONTENT_REMOVED,
        )

        notifications = list(Notification.objects.filter(recipient=self.recipient))

        self.assertEqual(notifications[0], newer)
        self.assertEqual(notifications[1], older)

    def test_notifications_are_available_through_recipient_reverse_relation(self):
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            type=Notification.Type.LIKE,
        )

        self.assertIn(notification, self.recipient.notifications.all())

    def test_notification_is_deleted_when_recipient_is_deleted(self):
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            type=Notification.Type.FOLLOW,
        )

        self.recipient.delete()

        self.assertFalse(Notification.objects.filter(id=notification.id).exists())

    def test_notification_is_deleted_when_actor_is_deleted(self):
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            type=Notification.Type.LIKE,
        )

        self.actor.delete()

        self.assertFalse(Notification.objects.filter(id=notification.id).exists())

    def test_notification_is_deleted_when_post_is_deleted(self):
        post = Post.objects.create(author=self.actor, content="Deleted post")
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            type=Notification.Type.LIKE,
            post=post,
        )

        post.delete()

        self.assertFalse(Notification.objects.filter(id=notification.id).exists())

    def test_notification_is_deleted_when_comment_is_deleted(self):
        post = Post.objects.create(author=self.recipient, content="A post")
        comment = Comment.objects.create(
            post=post,
            author=self.actor,
            content="Deleted comment",
        )
        notification = Notification.objects.create(
            recipient=self.recipient,
            actor=self.actor,
            type=Notification.Type.COMMENT,
            post=post,
            comment=comment,
        )

        comment.delete()

        self.assertFalse(Notification.objects.filter(id=notification.id).exists())
