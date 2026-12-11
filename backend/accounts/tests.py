from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import Follow, FollowRequest, Profile


User = get_user_model()


class UserModelTest(TestCase):
    def test_create_user_uses_default_role_and_is_active(self):
        user = User.objects.create_user(
            username="testuser",
            email="test@example.com",
            password="test-password",
        )

        self.assertEqual(user.role, User.Role.USER)
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_deactivated)

    def test_save_normalizes_username_and_email(self):
        user = User(
            username="  Mixed.Case  ",
            email="  Person@Example.COM  ",
        )

        user.save()

        user.refresh_from_db()
        self.assertEqual(user.username, "mixed.case")
        self.assertEqual(user.email, "person@example.com")

    def test_clean_normalizes_username_and_email(self):
        user = User(username="  Test_User  ", email="  Test@Example.COM  ")

        user.clean()

        self.assertEqual(user.username, "test_user")
        self.assertEqual(user.email, "test@example.com")

    def test_superuser_save_forces_admin_role(self):
        user = User.objects.create_superuser(
            username="RootUser",
            email="root@example.com",
            password="test-password",
            role=User.Role.MODERATOR,
        )

        self.assertTrue(user.is_superuser)
        self.assertEqual(user.role, User.Role.ADMIN)
        self.assertTrue(user.is_admin)
        self.assertTrue(user.is_mod)

    def test_is_admin_property_accepts_superuser_or_admin_role(self):
        regular_user = User(username="regular", role=User.Role.USER)
        moderator = User(username="moderator", role=User.Role.MODERATOR)
        admin = User(username="admin", role=User.Role.ADMIN)
        superuser = User(username="root", role=User.Role.USER, is_superuser=True)

        self.assertFalse(regular_user.is_admin)
        self.assertFalse(moderator.is_admin)
        self.assertTrue(admin.is_admin)
        self.assertTrue(superuser.is_admin)

    def test_is_mod_property_accepts_admin_moderator_or_superuser(self):
        regular_user = User(username="regular", role=User.Role.USER)
        moderator = User(username="moderator", role=User.Role.MODERATOR)
        admin = User(username="admin", role=User.Role.ADMIN)
        superuser = User(username="root", role=User.Role.USER, is_superuser=True)

        self.assertFalse(regular_user.is_mod)
        self.assertTrue(moderator.is_mod)
        self.assertTrue(admin.is_mod)
        self.assertTrue(superuser.is_mod)

    def test_is_deactivated_reflects_is_active(self):
        active_user = User(username="active", is_active=True)
        inactive_user = User(username="inactive", is_active=False)

        self.assertFalse(active_user.is_deactivated)
        self.assertTrue(inactive_user.is_deactivated)

    def test_username_validator_rejects_invalid_username(self):
        user = User(username="admin", email="admin@example.com")

        with self.assertRaises(ValidationError):
            user.full_clean()

    def test_related_profile_and_security_are_created_by_signal(self):
        user = User.objects.create_user(
            username="signaluser",
            email="signal@example.com",
            password="test-password",
        )

        self.assertTrue(hasattr(user, "profile"))
        self.assertTrue(hasattr(user, "security"))


class UserUniquenessTest(TestCase):
    def test_duplicate_username_is_rejected_case_insensitively(self):
        User.objects.create_user(
            username="Alice",
            email="alice@example.com",
            password="test-password",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create_user(
                    username="ALICE",
                    email="other@example.com",
                    password="test-password",
                )

    def test_duplicate_email_is_rejected_case_insensitively(self):
        User.objects.create_user(
            username="alice",
            email="Person@example.com",
            password="test-password",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create_user(
                    username="bob",
                    email="person@EXAMPLE.com",
                    password="test-password",
                )


class ProfileModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="profileuser",
            email="profile@example.com",
            password="test-password",
        )

    def test_profile_is_created_for_new_user_with_defaults(self):
        profile = self.user.profile

        self.assertEqual(profile.visibility, Profile.Visibility.PUBLIC)
        self.assertEqual(profile.theme, "classic")
        self.assertEqual(profile.site_theme, "classic")
        self.assertFalse(profile.right_picture_flip)
        self.assertFalse(profile.right_picture_tile)
        self.assertFalse(profile.left_picture_flip)
        self.assertFalse(profile.left_picture_tile)

    def test_profile_string_returns_username(self):
        self.assertEqual(str(self.user.profile), "profileuser")

    def test_profile_fields_can_be_updated(self):
        profile = self.user.profile
        profile.bio = "Test bio"
        profile.visibility = Profile.Visibility.PRIVATE
        profile.theme = "dark"
        profile.right_picture_flip = True
        profile.save()

        profile.refresh_from_db()
        self.assertEqual(profile.bio, "Test bio")
        self.assertEqual(profile.visibility, Profile.Visibility.PRIVATE)
        self.assertEqual(profile.theme, "dark")
        self.assertTrue(profile.right_picture_flip)

    def test_profile_is_deleted_with_user(self):
        profile_id = self.user.profile.id

        self.user.delete()

        self.assertFalse(Profile.objects.filter(id=profile_id).exists())


class FollowModelTest(TestCase):
    def setUp(self):
        self.follower = User.objects.create_user(
            username="follower",
            email="follower@example.com",
            password="test-password",
        )
        self.following = User.objects.create_user(
            username="following",
            email="following@example.com",
            password="test-password",
        )

    def test_follow_relationship_can_be_created(self):
        follow = Follow.objects.create(
            follower=self.follower,
            following=self.following,
        )

        self.assertIn(follow, self.follower.following_set.all())
        self.assertIn(follow, self.following.follower_set.all())

    def test_duplicate_follow_is_rejected(self):
        Follow.objects.create(follower=self.follower, following=self.following)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Follow.objects.create(
                    follower=self.follower,
                    following=self.following,
                )

    def test_user_cannot_follow_self(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Follow.objects.create(
                    follower=self.follower,
                    following=self.follower,
                )

    def test_follow_is_deleted_when_user_is_deleted(self):
        follow = Follow.objects.create(
            follower=self.follower,
            following=self.following,
        )

        self.following.delete()

        self.assertFalse(Follow.objects.filter(id=follow.id).exists())


class FollowRequestModelTest(TestCase):
    def setUp(self):
        self.requester = User.objects.create_user(
            username="requester",
            email="requester@example.com",
            password="test-password",
        )
        self.target = User.objects.create_user(
            username="target",
            email="target@example.com",
            password="test-password",
        )

    def test_follow_request_relationship_can_be_created(self):
        request = FollowRequest.objects.create(
            requester=self.requester,
            target=self.target,
        )

        self.assertIn(request, self.requester.sent_follow_requests.all())
        self.assertIn(request, self.target.received_follow_requests.all())

    def test_duplicate_follow_request_is_rejected(self):
        FollowRequest.objects.create(
            requester=self.requester,
            target=self.target,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                FollowRequest.objects.create(
                    requester=self.requester,
                    target=self.target,
                )

    def test_user_cannot_send_request_to_self(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                FollowRequest.objects.create(
                    requester=self.requester,
                    target=self.requester,
                )

    def test_follow_requests_are_ordered_newest_first(self):
        older_request = FollowRequest.objects.create(
            requester=self.requester,
            target=self.target,
        )

        other_requester = User.objects.create_user(
            username="otherrequester",
            email="other-requester@example.com",
            password="test-password",
        )
        newer_request = FollowRequest.objects.create(
            requester=other_requester,
            target=self.target,
        )

        requests = list(FollowRequest.objects.filter(target=self.target))
        self.assertEqual(requests[0], newer_request)
        self.assertEqual(requests[1], older_request)

    def test_follow_request_is_deleted_when_user_is_deleted(self):
        request = FollowRequest.objects.create(
            requester=self.requester,
            target=self.target,
        )

        self.target.delete()

        self.assertFalse(FollowRequest.objects.filter(id=request.id).exists())

