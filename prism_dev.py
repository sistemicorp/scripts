#!/usr/bin/python
# -*- coding: utf-8 -*-
"""
Sistemi Corporation, copyright, all rights reserved, 2019-2026
Martin Guthrie

"""
import os
import sys
import argparse
import re
import jstyleson
import importlib
import json
import time

from public.prism.api import ResultAPI
from public.prism.ResultBaseKeysV1 import ResultBaseKeysV1
from public.prism.script_lint import lint_script, errors, LEVEL_ERROR, LEVEL_WARN
from core.shared_state import SharedState
from core.test_item import EquipmentError
from prism_hook_check import hook_problem
from prism_result_scan import scan_result_file
from prism_subs import find_sub_items_replace

import logging
import logging.handlers as handlers
logger = logging.getLogger()

# packages added for the scripts, last in the path as in Prism
PACKAGES_DIR = os.path.join("public", "prism", "packages")
sys.path.append(os.path.abspath(PACKAGES_DIR))


class attrdict(dict):
    """
    Attribute Dictionary.

    Enables getting/setting/deleting dictionary keys via attributes.
    Getting/deleting a non-existent key via attribute raises `AttributeError`.
    Objects are passed to `__convert` before `dict.__setitem__` is called.

    This class rebinds `__setattr__` to call `dict.__setitem__`. Attributes
    will not be set on the object, but will be added as keys to the dictionary.
    This prevents overwriting access to built-in attributes. Since we defined
    `__getattr__` but left `__getattribute__` alone, built-in attributes will
    be returned before `__getattr__` is called. Be careful::

        >>> a = attrdict()
        >>> a['key'] = 'value'
        >>> a.key
        'value'
        >>> a['keys'] = 'oops'
        >>> a.keys
        <built-in method keys of attrdict object at 0xabcdef123456>

    Use `'key' in a`, not `hasattr(a, 'key')`, as a consequence of the above.
    """

    def __init__(self, *args, **kwargs):
        # We trust the dict to init itself better than we can.
        dict.__init__(self, *args, **kwargs)
        # Because of that, we do duplicate work, but it's worth it.
        for k, v in self.items():
            self.__setitem__(k, v)

    def __getattr__(self, k):
        try:
            return dict.__getitem__(self, k)
        except KeyError:
            # Maintain consistent syntactical behaviour.
            raise AttributeError(
                "'attrdict' object has no attribute '" + str(k) + "'"
            )

    def __setitem__(self, k, v):
        dict.__setitem__(self, k, attrdict.__convert(v))

    __setattr__ = __setitem__

    def __delattr__(self, k):
        try:
            dict.__delitem__(self, k)
        except KeyError:
            raise AttributeError(
                "'attrdict' object has no attribute '" + str(k) + "'"
            )

    @staticmethod
    def __convert(o):
        """
        Recursively convert `dict` objects in `dict`, `list`, `set`, and
        `tuple` objects to `attrdict` objects.
        """
        if isinstance(o, dict):
            o = attrdict(o)
        elif isinstance(o, list):
            o = list(attrdict.__convert(v) for v in o)
        elif isinstance(o, set):
            o = set(attrdict.__convert(v) for v in o)
        elif isinstance(o, tuple):
            o = tuple(attrdict.__convert(v) for v in o)
        return o


def item_enabled(item):
    """enable may be a bool, or "true"/"false" from a str sub"""
    enable = item.get("enable", True)
    if isinstance(enable, str):
        return enable.lower() == "true"
    return bool(enable)


def module_enabled(test):
    """a module is disabled with "enable": false in its options, the same check as Prism"""
    return bool(test.get("options", {}).get("enable", True))


# jig closed poll period, a driver can set "play_poll_sec", same limits as Prism
PLAY_POLL_SEC = 1
PLAY_POLL_MIN_SEC = 0.2
PLAY_POLL_MAX_SEC = 2


def play_poll_sec(value):
    """ The driver "play_poll_sec", clamped to the limits, a non number uses PLAY_POLL_SEC """
    if value is None:
        return PLAY_POLL_SEC
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        logger.warning("play_poll_sec {!r} is not a number, using {}".format(value, PLAY_POLL_SEC))
        return PLAY_POLL_SEC
    clamped = min(max(value, PLAY_POLL_MIN_SEC), PLAY_POLL_MAX_SEC)
    if clamped != value:
        logger.warning("play_poll_sec {} out of range {}..{}, using {}".format(
            value, PLAY_POLL_MIN_SEC, PLAY_POLL_MAX_SEC, clamped))
    return clamped


class ChanCon(object):

    def __init__(self, num=0, script=None, shared_state=None, script_filename="UNKNOWN",
                 operator="UNKNOWN"):
        self.logger = logging.getLogger("{}.{}".format(__class__.__name__, num))
        self.ch = num
        self.script = script
        self.shared_state = shared_state
        self.operator = operator
        self.num_channels = 0
        self._teardown = None  # (test class, teardown item) of the module running

        self.record = ResultBaseKeysV1(0, "prismdev", script_filename)
        self.record.record_info_set(script.get("info", {}))
        self.record.record_record_meta_init()

    def item_start(self):
        d = {"item": self._item,
             "config": self.script["config"],
             # item dict from the script,
             # ex {"id": "TST000", "enable": true,  "args": {"min": 0, "max": 2}}
             "options": self._options,  # options dict from the script, ex { "fail_fast": false }
             "record": self.record,

             # TODO: add more stuff as needed
             }
        self.record.record_item_create(d["item"]["id"])
        return attrdict(d)

    def item_end(self, item_result_state=ResultAPI.RECORD_RESULT_PASS, _next=None):
        self.logger.debug("{}, {}".format(self._item["id"], item_result_state))

        if self.record.record_test_get_result() not in [ResultAPI.RECORD_RESULT_UNKNOWN]:
            # there must have been another early failure, either a timeout or crash...
            # bail on processing, assume its already been done...
            self.logger.warning("record_test_set_result already set... aborting")
            return

        # process a list of results, set the final state to the first non pass state
        if isinstance(item_result_state, list):
            _final = ResultAPI.RECORD_RESULT_PASS
            if not item_result_state:
                self.logger.error("{} item_end() with no results".format(self._item["id"]))
                _final = ResultAPI.RECORD_RESULT_INTERNAL_ERROR
            for result in item_result_state:
                if result != ResultAPI.RECORD_RESULT_PASS:
                    _final = result
                    break
            item_result_state = _final

        self.record.record_test_set_result(item_result_state)
        self.record.record_item_end()

    def call_item(self, func):
        """Run an item method; a failed expect() ends the item INTERNAL_ERROR, and so does
        an item that returns without item_end(), or raises
        :return: the item result
        """
        num_items = len(self.record.record_items_get())
        try:
            func()
        except EquipmentError:
            self.logger.info("{} equipment error".format(self._item["id"]))
            self.item_end(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
        finally:
            if len(self.record.record_items_get()) == num_items:
                self.logger.error("{} ended without item_end(), INTERNAL_ERROR".format(
                    self._item["id"]))
                self._end_unrecorded_item()
        return self.record.record_test_get_result()

    def _end_unrecorded_item(self):
        """ Record the current item INTERNAL_ERROR, it was not recorded by item_end() """
        _item = self.record.record_item_get()
        if not _item or any(i is _item for i in self.record.record_items_get()):
            # item_start() was not called
            self.record.record_item_create(self._item["id"])
        self.record.record_test_set_result(ResultAPI.RECORD_RESULT_INTERNAL_ERROR)
        self.record.record_item_end()

    def _record_not_run(self, items):
        """ Record enabled items that did not run (fail_fast) as INCOMPLETE """
        for item in items:
            if item_enabled(item):
                self.logger.info("ITEM: {} not run".format(item["id"]))
                self.record.record_item_create(item["id"])
                self.record.record_test_set_result(ResultAPI.RECORD_RESULT_INCOMPLETE)
                self.record.record_item_end()

    def _failed(self, item_result=ResultAPI.RECORD_RESULT_PASS):
        """ :param item_result: result of the item, leave out to check only earlier items
        :return: True if the item, or an earlier item, did not pass
        """
        meta = self.record.record_meta_get_result()
        not_failed = self.record.RESULTS_NOT_FAILED
        return item_result not in not_failed or \
            meta not in not_failed + [ResultAPI.RECORD_RESULT_UNKNOWN]

    def _call_teardown(self, test_klass, item):
        """ Run the teardown (last) item of a module """
        self._teardown = None
        self.logger.info("ITEM: {}".format(item))
        if not item_enabled(item):
            logger.error("teardown (last item) script should not be disabled")
            return ResultAPI.RECORD_RESULT_PASS
        self._item = item
        if not getattr(test_klass, item["id"], False):
            msg = "method {} is not in module {}".format(item["id"], test_klass)
            self.logger.error(msg)
            raise ValueError(msg)
        return self.call_item(getattr(test_klass, item["id"]))

    def log_bullet(self, text, ovrwrite_last_line):
        self.logger.info("BULLET: {}".format(text))

    def run(self):
        show_pass_fail = None

        # process HW drivers
        num_channels = -1
        play = None
        poll_sec = PLAY_POLL_SEC
        for hwdrv in self.script["config"]["drivers"]:
            self.logger.info("Installing HWDRV: {}".format(hwdrv))

            if isinstance(hwdrv, list):
                _hwd, _args = hwdrv[0], hwdrv[1]
                hwdrv_sname = _hwd.split(".")[-1]
                i = importlib.import_module(_hwd)
                hwdriver = getattr(i, "HWDriver")()
                _num_channels, driver_type, drivers = hwdriver.discover_channels(_args)

            else:
                _hwd = hwdrv
                hwdrv_sname = _hwd.split(".")[-1]
                i = importlib.import_module(hwdrv)
                hwdriver = getattr(i, "HWDriver")()
                _num_channels, driver_type, drivers = hwdriver.discover_channels()

            if _num_channels >= 0:  # add to shared state if all good
                shared = False
                if _num_channels == 0:
                    shared = True
                self.shared_state.add_drivers(driver_type, drivers, shared)

                # call the player function if exist, ignore result, but see logs
                if drivers:
                    if drivers[0].get('rest'):
                        self.logger.warning("prism_dev has no REST API, starting without a client")
                    elif drivers[0].get('play', None) and play is None:
                        play = drivers[0].get('play')
                        poll_sec = play_poll_sec(drivers[0].get('play_poll_sec'))

                    if show_pass_fail is None:
                        show_pass_fail = drivers[0].get("show_pass_fail", None)
                        if show_pass_fail:
                            show_pass_fail(False, False, False)

            self.logger.info("{} - number channels {}".format(hwdrv_sname, _num_channels))
            if _num_channels == 0:
                # this HW DRV does not indicate number of channels, its a shared resource
                if not drivers:
                    raise ValueError('HWDRV {} shared, but no driver object'.format(
                        hwdrv_sname))
            elif _num_channels < 0:
                raise ValueError('Error returned by HWDRV {}'.format(hwdrv_sname))
            elif num_channels == -1:
                num_channels = _num_channels
            elif num_channels != _num_channels:
                self.logger.error(
                    "{} - number channels {} does not match previous HWDRV".format(
                        hwdriver, _num_channels))
                raise ValueError('Mismatch number of channels between HW Drivers')

        self.num_channels = num_channels
        self.logger.info("number channels {}".format(self.num_channels))
        if self.num_channels < 1:
            self.logger.error("Invalid number of channels, must be >0")
            raise ValueError('Invalid number of channels')
        if self.num_channels > 1:
            self.logger.warning("{} channels found, prism_dev runs channel 0 only, the others "
                                "are not tested".format(self.num_channels))

        if play is not None and callable(play):
            _play = False
            while not _play:
                _play = play()
                self.logger.info("player: {}".format(_play))
                if not _play:
                    time.sleep(poll_sec)

        aborted = True
        try:
            self._run_tests()
            aborted = False
        finally:
            # an exception or Ctrl-C still runs the module teardown, and publishes the result
            if self._teardown is not None:
                try:
                    self._call_teardown(*self._teardown)
                except BaseException as e:
                    self.logger.error("teardown: {!r}".format(e))
            # a run stopped by an exception did not finish, it is not a PASS even when
            # every item that was recorded passed
            state = None
            if aborted:
                self.logger.error("run stopped by an exception, result FAIL")
                state = ResultAPI.RECORD_RESULT_FAIL
            self.record.record_record_meta_fini(state)
            result_file = self.record.record_publish()

        if show_pass_fail is not None:
            p = f = o = False
            if self.record.record_meta_get_result() == ResultAPI.RECORD_RESULT_PASS:
                p = True
            elif self.record.record_meta_get_result() == ResultAPI.RECORD_RESULT_FAIL:
                f = True
            else:
                o = True
            show_pass_fail(p, f, o)

        return result_file

    def _run_tests(self):
        tests = self.script["tests"]
        for t_idx, test in enumerate(tests):
            fail_fast = self.script["config"].get("fail_fast", True)
            self._options = test.get("options", {})
            if not module_enabled(test):
                self.logger.info("Module: {}, disabled in its options, not run".format(
                    test["module"]))
                continue
            if "fail_fast" in self._options:
                fail_fast = self._options["fail_fast"]

            self.logger.info("Module: {}, fail_fast: {}".format(test["module"], fail_fast))
            test_module = importlib.import_module(test["module"])
            klass = test["module"].split(".")[-1]
            self.logger.debug("class: {}".format(klass))

            test_module_klass = getattr(test_module, klass)
            test_klass = test_module_klass(
                controller=self, chan=self.ch, shared_state=self.shared_state)
            self._teardown = (test_klass, test["items"][-1])

            stop = False
            for idx, item in enumerate(test["items"]):
                self.logger.info("ITEM: {}".format(item))
                if item_enabled(item):
                    self._item = item
                    if not getattr(test_klass, item["id"], False):
                        msg = "method {} is not in module {}".format(item["id"], test_klass)
                        self.logger.error(msg)
                        raise ValueError(msg)

                    if idx == len(test["items"]) - 1:
                        self._teardown = None
                    result = self.call_item(getattr(test_klass, item["id"]))
                    if fail_fast and self._failed(result):
                        stop = True
                        break

            # run teardown if not done so already
            not_run = test["items"][idx + 1:-1] if stop else []
            if self._teardown is not None:
                result = self._call_teardown(*self._teardown)
                stop = stop or self._failed(result)

            if fail_fast and (stop or self._failed()):
                # the enabled items that did not run, and the modules after this one
                for _test in tests[t_idx + 1:]:
                    if module_enabled(_test):
                        not_run += _test["items"]
                self._record_not_run(not_run)
                break


def setup_logging(log_file_name_prefix="log", level=logging.INFO, path="./log"):
    global logger
    logger = logging.getLogger()
    logger.setLevel(level)

    log_file_name_prefix = os.path.basename(log_file_name_prefix)

    if not os.path.exists(path):
        os.makedirs(path)

    # Here we define our formatter
    FORMAT = ("%(relativeCreated)5d %(filename)30s:%(lineno)4s - %(name)30s:%(funcName)20s() "
              "%(levelname)-5.5s : %(message)s")
    formatter = logging.Formatter(FORMAT)

    allLogHandler_filename = os.path.join(path, "".join([log_file_name_prefix, ".log"]))
    allLogHandler = handlers.RotatingFileHandler(
        allLogHandler_filename, maxBytes=1024 * 1024, backupCount=4)
    allLogHandler.setLevel(logging.INFO)
    allLogHandler.setFormatter(formatter)

    consoleHandler = logging.StreamHandler()
    consoleHandler.setFormatter(formatter)

    logger.addHandler(allLogHandler)
    logger.addHandler(consoleHandler)


def read_json_file_to_dict(file):
    if not os.path.isfile(file):
        msg = "Unable to find json file %s" % file
        logger.error(msg)
        return False, msg

    with open(file) as f:
        json_data = f.read()

    try:
        result_dict = jstyleson.loads(json_data)  # OK

    except Exception as e:
        logger.error(e)
        return False, e

    return True, result_dict


def parse_args():
    """
    :return: args
    """
    epilog = """
Usage examples:
    python prism_dev.py --script ./public/prism/scripts/example/prod_v0/prod_0.scr
    python prism_dev.py --script ./public/prism/scripts/example/first_test/P001_BLT_00.scr
    python prism_dev.py --lint --script ./public/prism/scripts/example/prod_v0/prod_1.scr
    python prism_dev.py --script ./public/prism/scripts/example/BOND_v0/bond_update_0.scr \\
        --sub BondName=EXAMPLE

Exit code 0 if the result is PASS (and --result-scan finds no errors), else 1.

Sistemi Corporation, copyright, all rights reserved, 2019-2026
    """
    parser = argparse.ArgumentParser(description='prism_dev',
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog=epilog)

    parser.add_argument("--script",
                        dest="script",
                        action="store",
                        required=True,
                        help="Path to script file to run")

    parser.add_argument("--lint",
                        dest="lint",
                        action="store_true",
                        help="Only lint the script and its test code, exit 1 on errors")

    parser.add_argument("--sub",
                        dest="subs",
                        action="append",
                        default=[],
                        metavar="KEY=VALUE",
                        help="Value of a script sub, instead of its default, can be repeated")

    parser.add_argument("--result-scan",
                        dest="result_scan",
                        action="store_true",
                        help="Scan result file for correctness")

    args = parser.parse_args()
    args_dict = vars(args)
    return args_dict


CI_ENV = "CI"  # set by GitHub Actions and others, nobody commits from that clone


def warn_hook():
    """Log a warning if commits of this clone don't get a new version, it is not a lint error"""
    if os.environ.get(CI_ENV):
        return
    problem = hook_problem(os.path.dirname(os.path.abspath(__file__)))
    if problem:
        logger.warning(f"{LEVEL_WARN} {problem}")


def lint(script, subs_applied):
    """Log the lint findings.
    :return: True if there are no errors
    """
    findings = lint_script(script, subs_applied=subs_applied)
    for f in findings:
        logger.log(logging.ERROR if f.level == LEVEL_ERROR else logging.WARNING, f)
    warn_hook()
    num_errors = len(errors(findings))
    logger.info("Script lint: {} errors, {} warnings".format(
        num_errors, len(findings) - num_errors))
    return num_errors == 0


# value for a sub with no default or choices
SUB_PLACEHOLDER_STR = "prismdev"
SUB_PLACEHOLDER_NUM = 0


def parse_sub_values(subs):
    """ --sub KEY=VALUE arguments to a dict
    :return: {key: value}, or None on error
    """
    values = {}
    for item in subs or []:
        key, sep, value = item.partition("=")
        if not sep or not key:
            logger.error("--sub {} must be KEY=VALUE".format(item))
            return None
        values[key] = value
    return values


def apply_sub_defaults(script, values=None):
    """ Fill each script sub with values[name], else its default, its first choice, or a
    placeholder
    - in the Prism GUI the operator enters the subs, here nobody is asked
    - values: {name: <str>} from --sub, a name the script has no sub for is an error
    :return: script without subs, or None on error
    """
    values = values or {}
    unknown = set(values) - set(script.get("subs", {}))
    if unknown:
        logger.error("--sub {} is not a sub of the script".format(", ".join(sorted(unknown))))
        return None
    replacements = []
    for name, sub in script.get("subs", {}).items():
        if name in values:
            value = values[name]
            regex = sub.get("regex")
            if regex and not re.search(regex, value):
                logger.error("--sub {}={} does not match its regex {}".format(name, value, regex))
                return None
        elif "default" in sub:
            value = sub["default"]
        elif sub.get("choices"):
            value = sub["choices"][0]
        elif sub.get("type") == "num":
            value = SUB_PLACEHOLDER_NUM
        else:
            value = SUB_PLACEHOLDER_STR
        logger.info("sub {} = {}".format(name, value))
        replacements.append({name: str(value)})

    script_text = find_sub_items_replace(json.dumps(script), replacements)
    if script_text is None:
        return None
    try:
        script = jstyleson.loads(script_text)
    except Exception as e:
        logger.error("script after subs is not valid JSON: {}".format(e))
        return None
    script.pop("subs", None)
    return script


def script_validated(script):
    if not lint(script, subs_applied=True):
        return False

    logger.info("Script passed validation tests")
    return True


def close_drivers(shared_state):
    """ Reset the jig and close each driver, channel 0 includes the shared drivers
    - jig_reset is called at the end of testing, like Prism does
    - an error in one driver does not stop the others
    """
    for d in shared_state.get_drivers(0):
        for name in ["jig_reset", "close"]:
            func = d["obj"].get(name, None)
            if not callable(func):
                continue
            try:
                func()
            except Exception as e:
                logger.error("{} {}: {!r}".format(d["type"], name, e))


def main():
    setup_logging(log_file_name_prefix="dev", path="log")

    args = parse_args()
    logger.info("args: {}".format(args))
    if args is None:
        logger.error("Failed to parse args")
        return 1

    # read script
    success, script = read_json_file_to_dict(args["script"])
    if not success:
        logger.error(script)
        return 1

    if args["lint"]:
        return 0 if lint(script, subs_applied=False) else 1

    sub_values = parse_sub_values(args.get("subs"))
    if sub_values is None:
        return 1
    if script.get("subs", False) or sub_values:
        script = apply_sub_defaults(script, sub_values)
        if script is None:
            logger.error("Script subs failed")
            return 1

    # validate script
    if not script_validated(script):
        logger.error("Script failed to validate")
        return 1

    shared_state = SharedState()

    con = ChanCon(0, script, shared_state, args["script"])
    try:
        result_file = con.run()
    finally:
        close_drivers(shared_state)

    # TODO: publish shutdown

    result = con.record.record_meta_get_result()
    retcode = 0 if result == ResultAPI.RECORD_RESULT_PASS else 1
    if args["result_scan"]:
        logger.info(f"Running result record scan on {result_file}")
        if scan_result_file(result_file):
            retcode = 1

    return retcode


if __name__ == "__main__":
    retcode = main()
    sys.exit(retcode)
