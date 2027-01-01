from django.test import SimpleTestCase

from config.utils import str_to_bool, str_to_tuple


class UtilsTests(SimpleTestCase):
    def test_str_to_bool(self):
        for value in ("true", "True", "1", "t", "y", "yes", "YES"):
            with self.subTest(value=value):
                self.assertTrue(str_to_bool(value))
        for value in ("false", "0", "n", "no", ""):
            with self.subTest(value=value):
                self.assertFalse(str_to_bool(value))

    def test_str_to_tuple(self):
        self.assertEqual(str_to_tuple("a,b,c"), ("a", "b", "c"))
        self.assertEqual(str_to_tuple("a, b, c"), ("a", "b", "c"))
        self.assertEqual(str_to_tuple("a|b", separator="|"), ("a", "b"))
        self.assertEqual(str_to_tuple("single"), ("single",))
