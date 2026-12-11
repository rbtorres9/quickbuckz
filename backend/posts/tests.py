from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Comment, Like, Post, post_path


User = get_user_model()


class PostModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="postauthor",
            email="postauthor@example.com",
            password="test-password",
        )

    def test_post_can_be_created(self):
        post = Post.objects.create(author=self.user, content="A test post")

        self.assertEqual(post.author, self.user)
        self.assertEqual(post.content, "A test post")
        self.assertFalse(post.image)
        self.assertIsNotNone(post.created_at)
        self.assertIsNotNone(post.updated_at)

    def test_post_string_uses_username_and_first_30_characters(self):
        short_post = Post.objects.create(author=self.user, content="Short post")
        long_post = Post.objects.create(
            author=self.user,
            content="This is a post with more than thirty characters",
        )

        self.assertEqual(str(short_post), "postauthor: Short post")
        self.assertEqual(str(long_post), f"postauthor: {long_post.content[:30]}")

    def test_post_update_changes_updated_at(self):
        post = Post.objects.create(author=self.user, content="Before")
        original_updated_at = post.updated_at

        post.content = "After"
        post.save()
        post.refresh_from_db()

        self.assertEqual(post.content, "After")
        self.assertGreaterEqual(post.updated_at, original_updated_at)

    def test_post_is_deleted_when_author_is_deleted(self):
        post = Post.objects.create(author=self.user, content="Deleted with author")

        self.user.delete()

        self.assertFalse(Post.objects.filter(id=post.id).exists())

    def test_post_image_path_is_normalized_and_scoped(self):
        post = Post(author=self.user)

        path = post_path(post, "Photo.PNG")

        self.assertTrue(path.startswith("posts/images/"))
        self.assertTrue(path.lower().endswith(".png"))


class LikeModelTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="liker",
            email="liker@example.com",
            password="test-password",
        )
        self.author = User.objects.create_user(
            username="likedauthor",
            email="likedauthor@example.com",
            password="test-password",
        )
        self.post = Post.objects.create(author=self.author, content="Like this post")

    def test_like_can_be_created(self):
        like = Like.objects.create(user=self.user, post=self.post)

        self.assertEqual(like.user, self.user)
        self.assertEqual(like.post, self.post)
        self.assertIn(like, self.user.likes.all())
        self.assertIn(like, self.post.likes.all())
        self.assertIsNotNone(like.created_at)

    def test_duplicate_like_is_rejected(self):
        Like.objects.create(user=self.user, post=self.post)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Like.objects.create(user=self.user, post=self.post)

    def test_like_is_deleted_when_user_is_deleted(self):
        like = Like.objects.create(user=self.user, post=self.post)

        self.user.delete()

        self.assertFalse(Like.objects.filter(id=like.id).exists())

    def test_like_is_deleted_when_post_is_deleted(self):
        like = Like.objects.create(user=self.user, post=self.post)

        self.post.delete()

        self.assertFalse(Like.objects.filter(id=like.id).exists())


class CommentModelTest(TestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            username="commentauthor",
            email="commentauthor@example.com",
            password="test-password",
        )
        self.post = Post.objects.create(author=self.author, content="Comment on this")

    def test_comment_can_be_created(self):
        comment = Comment.objects.create(
            post=self.post,
            author=self.author,
            content="A comment",
        )

        self.assertEqual(comment.post, self.post)
        self.assertEqual(comment.author, self.author)
        self.assertEqual(comment.content, "A comment")
        self.assertIn(comment, self.post.comments.all())
        self.assertIn(comment, self.author.comments.all())

    def test_comments_are_ordered_by_created_at(self):
        first = Comment.objects.create(
            post=self.post,
            author=self.author,
            content="First",
        )
        second = Comment.objects.create(
            post=self.post,
            author=self.author,
            content="Second",
        )

        comments = list(Comment.objects.filter(post=self.post))

        self.assertEqual(comments, [first, second])

    def test_comment_string_uses_author_and_short_content(self):
        short_comment = Comment.objects.create(
            post=self.post,
            author=self.author,
            content="Short comment",
        )
        long_comment = Comment.objects.create(
            post=self.post,
            author=self.author,
            content="This comment is definitely longer than twenty",
        )

        self.assertEqual(str(short_comment), "commentauthor: Short comment")
        self.assertEqual(
            str(long_comment),
            f"commentauthor: {long_comment.content[:20]}...",
        )

    def test_comment_is_deleted_when_post_is_deleted(self):
        comment = Comment.objects.create(
            post=self.post,
            author=self.author,
            content="Deleted with post",
        )

        self.post.delete()

        self.assertFalse(Comment.objects.filter(id=comment.id).exists())

    def test_comment_is_deleted_when_author_is_deleted(self):
        comment = Comment.objects.create(
            post=self.post,
            author=self.author,
            content="Deleted with author",
        )

        self.author.delete()

        self.assertFalse(Comment.objects.filter(id=comment.id).exists())


class PostActivityIntegrationTest(APITestCase):
    def setUp(self):
        self.author = User.objects.create_user(
            username="integrationauthor",
            email="integration-author@example.com",
            password="test-password",
        )
        self.other_user = User.objects.create_user(
            username="integrationuser",
            email="integration-user@example.com",
            password="test-password",
        )

    def test_user_can_create_then_delete_post_through_api(self):
        self.client.force_authenticate(user=self.author)

        create_response = self.client.post(
            reverse("post-list"),
            {"content": "Created through the API"},
            format="json",
        )

        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_response.data["content"], "Created through the API")
        self.assertEqual(create_response.data["author"], "integrationauthor")

        post = Post.objects.get(id=create_response.data["id"])
        self.assertEqual(post.author, self.author)

        delete_response = self.client.delete(reverse("post-detail", args=[post.id]))

        self.assertEqual(delete_response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Post.objects.filter(id=post.id).exists())

    def test_user_can_create_then_delete_comment_through_api(self):
        post = Post.objects.create(
            author=self.author,
            content="Post for API comment",
        )
        self.client.force_authenticate(user=self.other_user)

        create_response = self.client.post(
            reverse("post-comment", args=[post.id]),
            {"content": "Comment created through the API"},
            format="json",
        )

        self.assertEqual(create_response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_response.data["content"], "Comment created through the API")

        comment = Comment.objects.get(id=create_response.data["id"])
        self.assertEqual(comment.post, post)
        self.assertEqual(comment.author, self.other_user)

        delete_response = self.client.delete(
            f'{reverse("post-comment", args=[post.id])}?comment_id={comment.id}'
        )

        self.assertEqual(delete_response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Comment.objects.filter(id=comment.id).exists())

    def test_user_can_like_then_unlike_post_through_api(self):
        post = Post.objects.create(
            author=self.author,
            content="Post for API like",
        )
        self.client.force_authenticate(user=self.other_user)

        like_response = self.client.post(reverse("post-like", args=[post.id]))

        self.assertEqual(like_response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(like_response.data["is_liked"])
        self.assertEqual(like_response.data["likes_count"], 1)
        self.assertTrue(
            Like.objects.filter(user=self.other_user, post=post).exists()
        )

        unlike_response = self.client.delete(reverse("post-like", args=[post.id]))

        self.assertEqual(unlike_response.status_code, status.HTTP_200_OK)
        self.assertFalse(unlike_response.data["is_liked"])
        self.assertEqual(unlike_response.data["likes_count"], 0)
        self.assertFalse(
            Like.objects.filter(user=self.other_user, post=post).exists()
        )
