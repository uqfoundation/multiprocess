#!/usr/bin/env python
import os
import pathlib
import sys
import time
import unittest

_PKG_ROOT = str(pathlib.Path(__file__).resolve().parents[2])
if _PKG_ROOT not in sys.path:
    sys.path.insert(0, _PKG_ROOT)
_existing_pythonpath = os.environ.get("PYTHONPATH", "")
if _PKG_ROOT not in _existing_pythonpath.split(os.pathsep):
    os.environ["PYTHONPATH"] = (
        f"{_PKG_ROOT}{os.pathsep}{_existing_pythonpath}"
        if _existing_pythonpath
        else _PKG_ROOT
    )

import multiprocess


class CustomError(Exception):
    def __init__(self):
        super().__init__("something went wrong")


def _return_custom_error(_):
    return CustomError()


def _raise_custom_error(_):
    raise CustomError()


def _mixed_item(x):
    if x == 1:
        return CustomError()
    return x * 10


def _slow_ok(x):
    time.sleep(0.1)
    return x + 1


def _add_one(x):
    return x + 1


class TestPoolUnpickleResult(unittest.TestCase):
    def test_map_async_returning_unpicklable_exception_raises(self):
        with multiprocess.Pool(1) as pool:
            result = pool.map_async(_return_custom_error, ["A", "B", "C"])
            with self.assertRaises(TypeError):
                result.get(timeout=5)
            self.assertEqual(pool.map(_add_one, [1, 2, 3]), [2, 3, 4])

    def test_map_returning_unpicklable_exception_raises(self):
        with multiprocess.Pool(1) as pool:
            with self.assertRaises(TypeError):
                pool.map(_return_custom_error, ["A", "B", "C"])
            self.assertEqual(pool.map(_add_one, [1, 2, 3]), [2, 3, 4])

    def test_close_and_join_with_unpicklable_exception(self):
        pool = multiprocess.Pool(1)
        result = pool.map_async(_return_custom_error, ["A", "B"])
        pool.close()
        pool.join()
        with self.assertRaises(TypeError):
            result.get(timeout=1)

    def test_apply_async_returning_unpicklable_exception(self):
        errors = []
        with multiprocess.Pool(1) as pool:
            result = pool.apply_async(
                _return_custom_error,
                ("A",),
                error_callback=errors.append,
            )
            with self.assertRaises(TypeError):
                result.get(timeout=5)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], TypeError)

    def test_apply_async_raising_unpicklable_exception(self):
        with multiprocess.Pool(1) as pool:
            result = pool.apply_async(_raise_custom_error, ("A",))
            with self.assertRaises(TypeError):
                result.get(timeout=5)

    def test_imap_mixed_valid_and_unpicklable_items(self):
        with multiprocess.Pool(2) as pool:
            it = pool.imap(_mixed_item, [0, 1, 2])
            self.assertEqual(it.next(timeout=5), 0)
            with self.assertRaises(TypeError):
                it.next(timeout=5)
            self.assertEqual(it.next(timeout=5), 20)
            with self.assertRaises(StopIteration):
                it.next(timeout=5)

    def test_concurrent_multi_chunk_good_and_bad_jobs(self):
        with multiprocess.Pool(2) as pool:
            r_bad = pool.map_async(
                _return_custom_error,
                ["A", "B", "C", "D"],
                chunksize=1,
            )
            r_good = pool.map_async(_slow_ok, [10, 20, 30], chunksize=1)
            self.assertEqual(r_good.get(timeout=5), [11, 21, 31])
            with self.assertRaises(TypeError):
                r_bad.get(timeout=5)


if __name__ == "__main__":
    unittest.main()
