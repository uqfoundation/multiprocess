#!/usr/bin/env python
import io
import logging
import multiprocessing
import os
import pathlib
import sys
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


class _QueueHandler(logging.Handler):
    def __init__(self, queue):
        super().__init__()
        self.queue = queue

    def emit(self, record):
        self.queue.put((record.processName, multiprocess.current_process().name))


def _worker_log_process_name(queue):
    logger = logging.getLogger("multiprocess.test.process_name")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    handler = _QueueHandler(queue)
    logger.addHandler(handler)
    try:
        logger.info("hello from child")
    finally:
        logger.removeHandler(handler)


def _worker_rename_and_log(queue):
    multiprocess.current_process().name = "dynamically-renamed-worker"
    _worker_log_process_name(queue)


def _worker_formatted_log(queue):
    stream = io.StringIO()
    logger = logging.getLogger("multiprocess.test.formatted")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter("%(processName)s:%(message)s"))
    logger.addHandler(handler)
    try:
        logger.info("ping")
        queue.put(stream.getvalue().strip())
    finally:
        logger.removeHandler(handler)
        handler.close()


def _stdlib_worker_log(queue):
    record = logging.LogRecord(
        "multiprocess.test.stdlib",
        logging.INFO,
        __file__,
        1,
        "stdlib",
        (),
        None,
    )
    queue.put(record.processName)


def _pool_worker_log_name(_):
    record = logging.LogRecord(
        "multiprocess.test.pool_name",
        logging.INFO,
        __file__,
        1,
        "hello from pool",
        (),
        None,
    )
    return record.processName, multiprocess.current_process().name


class TestLoggingProcessName(unittest.TestCase):
    def test_custom_process_name_propagated_to_logging(self):
        queue = multiprocess.Queue()
        proc = multiprocess.Process(
            target=_worker_log_process_name,
            name="custom-worker",
            args=(queue,),
        )
        proc.start()
        proc.join(timeout=10)
        self.assertEqual(proc.exitcode, 0)
        logged_name, mp_name = queue.get(timeout=5)
        self.assertEqual(mp_name, "custom-worker")
        self.assertEqual(logged_name, "custom-worker")

    def test_default_process_name_propagated_to_logging(self):
        queue = multiprocess.Queue()
        proc = multiprocess.Process(
            target=_worker_log_process_name,
            args=(queue,),
        )
        proc.start()
        proc.join(timeout=10)
        self.assertEqual(proc.exitcode, 0)
        logged_name, mp_name = queue.get(timeout=5)
        self.assertEqual(logged_name, mp_name)
        self.assertNotEqual(logged_name, "MainProcess")

    def test_pool_worker_name_propagated_to_logging(self):
        with multiprocess.Pool(1) as pool:
            logged_name, mp_name = pool.map(_pool_worker_log_name, [0])[0]
        self.assertEqual(logged_name, mp_name)
        self.assertIn("PoolWorker", logged_name)

    def test_current_process_rename_propagated_to_logging(self):
        current = multiprocess.current_process()
        original_name = current.name
        try:
            current.name = "renamed-main"
            record = logging.LogRecord(
                "multiprocess.test.rename",
                logging.INFO,
                __file__,
                1,
                "renamed",
                (),
                None,
            )
            self.assertEqual(record.processName, "renamed-main")
        finally:
            current.name = original_name

        queue = multiprocess.Queue()
        proc = multiprocess.Process(
            target=_worker_rename_and_log,
            name="initial-worker",
            args=(queue,),
        )
        proc.start()
        proc.join(timeout=10)
        self.assertEqual(proc.exitcode, 0)
        logged_name, mp_name = queue.get(timeout=5)
        self.assertEqual(mp_name, "dynamically-renamed-worker")
        self.assertEqual(logged_name, "dynamically-renamed-worker")

    def test_formatted_process_name_and_stdlib_coexistence(self):
        stdlib_queue = multiprocessing.Queue()
        stdlib_proc = multiprocessing.Process(
            target=_stdlib_worker_log,
            name="stdlib-worker",
            args=(stdlib_queue,),
        )
        stdlib_proc.start()
        stdlib_proc.join(timeout=10)
        self.assertEqual(stdlib_proc.exitcode, 0)
        self.assertEqual(stdlib_queue.get(timeout=5), "stdlib-worker")

        mp_queue = multiprocess.Queue()
        mp_proc = multiprocess.Process(
            target=_worker_formatted_log,
            name="mp-worker",
            args=(mp_queue,),
        )
        mp_proc.start()
        mp_proc.join(timeout=10)
        self.assertEqual(mp_proc.exitcode, 0)
        self.assertEqual(mp_queue.get(timeout=5), "mp-worker:ping")

        main_record = logging.LogRecord(
            "multiprocess.test.main",
            logging.INFO,
            __file__,
            1,
            "main",
            (),
            None,
        )
        self.assertEqual(main_record.processName, "MainProcess")


if __name__ == "__main__":
    unittest.main()
