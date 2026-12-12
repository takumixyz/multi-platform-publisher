import unittest
from publisher.filler import classify_login

MARKERS = ("扫码登录", "请登录", "登录后", "Sign in", "Log in")

class TestClassifyLogin(unittest.TestCase):
    def test_youtube_signin_page_with_create_account(self):
        # Measured: the YouTube sign-in page body contains "Create account";
        # that must not make it look signed in
        text = "Sign in to continue to YouTube Email or phone Create account"
        self.assertIs(classify_login("https://studio.youtube.com/", text, MARKERS), True)

    def test_qr_login_marker_wins_over_upload_word(self):
        text = "扫码登录 上传视频 创作中心"
        self.assertIs(classify_login("https://creator.douyin.com/", text, MARKERS), True)

    def test_blank_page_is_unknown_not_logged_in(self):
        self.assertIsNone(classify_login("https://member.bilibili.com/", "  ", MARKERS))
        self.assertIsNone(classify_login("https://creator.douyin.com/", "加载中...", MARKERS))

    def test_login_url(self):
        self.assertIs(classify_login("https://passport.bilibili.com/login", "x"*100, MARKERS), True)

    def test_real_upload_page_looks_logged_in(self):
        text = "上传视频 标题 简介 标签 封面 立即投稿 " * 3
        self.assertIs(classify_login("https://member.bilibili.com/", text, MARKERS), False)

if __name__ == "__main__":
    unittest.main()
