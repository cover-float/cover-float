# Copyright (C) 2025-26 Harvey Mudd College
#
# SPDX-License-Identifier: Apache-2.0
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
# http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, any work distributed under the
# License is distributed on an “AS IS” BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND,
# either express or implied. See the License for the specific language governing permissions
# and limitations under the License.

"""
Angela Zheng (angela20061015@gmail.com)

Created:        February 10, 2026
Last Edited:    November 29, 2026
"""

# TODO: For future: implement logic to get different a and b exponents in regular cases
import random
from random import seed
from typing import TextIO

from cover_float.common.config import Config
from cover_float.common.constants import (
    BIASED_EXP,
    EXPONENT_BITS,
    FLOAT_FMTS,
    MANTISSA_BITS,
    OP_ADD,
    OP_SUB,
    ROUND_NEAR_EVEN,
)
from cover_float.common.util import reproducible_hash
from cover_float.reference import run_and_store_test_vector
from cover_float.testgen.model import register_model


def decimalComponentsToHex(fmt: str, sign: int, biased_exp: int, mantissa: int) -> str:
    """Converts binary fp components into a 32-character padded hex string."""
    b_sign = f"{sign:01b}"
    b_exp = f"{biased_exp:0{EXPONENT_BITS[fmt]}b}"
    b_man = f"{mantissa:0{MANTISSA_BITS[fmt]}b}"
    bits = b_sign + b_exp + b_man
    return f"{int(bits, 2):032X}"


def writeAdd(fmt: str, a_hex: str, b_hex: str, test_f: TextIO, cover_f: TextIO, config: Config) -> None:
    run_and_store_test_vector(
        f"{OP_ADD}_{ROUND_NEAR_EVEN}_{a_hex}_{b_hex}_{32 * '0'}_{fmt}_{32 * '0'}_{fmt}_00", test_f, cover_f, config
    )


def writeSub(fmt: str, a_hex: str, b_hex: str, test_f: TextIO, cover_f: TextIO, config: Config) -> None:
    run_and_store_test_vector(
        f"{OP_SUB}_{ROUND_NEAR_EVEN}_{a_hex}_{b_hex}_{32 * '0'}_{fmt}_{32 * '0'}_{fmt}_00", test_f, cover_f, config
    )


def makeNegPMantissas(fmt: str) -> tuple[int, int]:
    """Create mantissas for the most extreme cancellation (d = -p)"""
    m = MANTISSA_BITS[fmt]

    a_m = 0  # A = 1.00...0 (Mantissa 0)
    b_m = (1 << m) - 1  # B = 1.11...1 (Mantissa all 1s)

    return a_m, b_m


def makeCancellationMantissas(fmt: str, d: int) -> tuple[int, int]:
    """Generate identical -d bits for both mantissas such that exactly -d bits cancel."""
    m = MANTISSA_BITS[fmt]
    k = -d

    # generate identical prefixes for both operands
    if k > 1:
        a_prefix = random.getrandbits(k - 1) << (m - k + 1)
        b_prefix = a_prefix
    else:
        a_prefix = 0
        b_prefix = 0

    diff_bit = 1 << (m - k)  # differing bit

    # randomly generate tails for both operands
    if k < (m - 1):
        a_tail = 1 << (m - k - 2) | random.getrandbits(m - k - 2)
        b_tail = random.getrandbits(m - k - 2)
    else:
        a_tail = 0
        b_tail = 0

    a_m = a_prefix | diff_bit | a_tail
    b_m = b_prefix | b_tail

    return a_m, b_m


def makeOffsetCancellationMantissas(fmt: str, d: int) -> tuple[int, int]:
    """Generate bits for mantissas such that exactly -d bits cancel for exponents differing by one."""
    m = MANTISSA_BITS[fmt]
    k = -d
    # fill the front of a's mantissa with d 0s and the front of b's mantissa with (d-1) 1s (-1 for leading 1)
    a_prefix = 0
    b_prefix = ((1 << (k - 1)) - 1) << (m - k + 1)
    # randomly generate tails for both operands
    if k <= (m - 1):
        a_tail = 1 << (m - k - 1)
        if k < m - 1:
            a_tail |= random.getrandbits(m - k - 2)
        b_tail = random.getrandbits(m - k)
    else:
        a_tail = 0
        b_tail = 0

    a_m = a_prefix | a_tail
    b_m = b_prefix | b_tail

    return a_m, b_m


def makeNoCancelMantissas(fmt: str) -> tuple[int, int]:
    """Generate mantissas that result in no bit cancellation (d = 0)"""
    m = MANTISSA_BITS[fmt]

    a_m = (1 << m) - 1
    b_m = ((1 << (m - 1)) - 1) << 1

    return a_m, b_m


def makeCarryMantissas(fmt: str, exp_diff: int) -> tuple[int, int]:
    """Generate mantissas that will cause a carry (d = +1) given an exponent difference"""
    m = MANTISSA_BITS[fmt]

    # set leading bits that will cause the carry
    a_m = ((1 << exp_diff) - 1) << (m - exp_diff)
    b_m = 1 << (m - 1)

    # randomly generate tail of mantissas
    a_m |= random.getrandbits(m - exp_diff)
    b_m |= random.getrandbits(m - 1)

    return a_m, b_m


def makeTestVectors(
    fmt: str, d: int, operation: str, offset: bool, test_f: TextIO, cover_f: TextIO, config: Config
) -> None:
    m = MANTISSA_BITS[fmt]
    p = m + 1
    min_exp, max_exp = BIASED_EXP[fmt]

    is_carry = False
    is_add = operation == "add"
    write_fn = writeAdd if is_add else writeSub

    # Randomly generate exponents
    a_exp = random.randint(min_exp - d + 1, max_exp)
    b_exp = a_exp

    # Generate mantissas based on d
    if d == 1:
        is_carry = True
        exp_diff = random.randint(0, m)
        a_m, b_m = makeCarryMantissas(fmt, exp_diff)

        # make sure both exponents are in range
        a_exp = random.randint(min_exp + exp_diff, max_exp)
        b_exp = a_exp - exp_diff
    elif d == 0:
        a_m, b_m = makeNoCancelMantissas(fmt)
        b_exp -= 1
    elif d == -p:
        a_m, b_m = makeNegPMantissas(fmt)
        b_exp -= 1
    elif offset:
        a_m, b_m = makeOffsetCancellationMantissas(fmt, d)
        b_exp -= 1
    else:
        a_m, b_m = makeCancellationMantissas(fmt, d)

    # Determine sign of a
    a_sign = random.randint(0, 1)
    # Sign assignment of b based on whether d is 1
    b_sign = a_sign
    if not is_add:
        b_sign = 1 - a_sign
    if not is_carry:
        a_sign = 1 - a_sign

    a_hex = decimalComponentsToHex(fmt, a_sign, a_exp, a_m)
    b_hex = decimalComponentsToHex(fmt, b_sign, b_exp, b_m)

    # Randomly choose order of inputs
    if random.random() > 0.5:
        a_hex, b_hex = b_hex, a_hex

    write_fn(fmt, a_hex, b_hex, test_f, cover_f, config)


def CancellationTests(test_f: TextIO, cover_f: TextIO, config: Config, fmt: str) -> None:
    p = MANTISSA_BITS[fmt] + 1

    for d in range(-p, 2):  # [-p, +1]
        for offset in (True, False):  # for d from 2 to p-1, generate both same exponent and differing exponent
            if offset and d in [-p, 0, 1]:
                continue  # avoid overduplicating
            hashval = reproducible_hash(OP_ADD + fmt + "b12" + str(offset))
            seed(hashval)
            makeTestVectors(fmt, d, "add", offset, test_f, cover_f, config)
            hashval = reproducible_hash(OP_SUB + fmt + "b12" + str(offset))
            seed(hashval)
            makeTestVectors(fmt, d, "sub", offset, test_f, cover_f, config)


@register_model("B12")
def main(config: Config, test_f: TextIO, cover_f: TextIO) -> None:
    test_f.write("// Cancellation tests\n")
    test_f.write("// Operations: ADD, SUB\n")

    for fmt in FLOAT_FMTS:
        CancellationTests(test_f, cover_f, config, fmt)
