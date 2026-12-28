import argparse
from pathlib import Path
from typing import Optional
from enum import IntEnum
import numpy as np

class Dot(IntEnum):
    """
    State for each Dot in Dadda
    """
    NONE    = 0
    FALSE   = 1
    TRUE    = 2
    CARRY   = 3

class DaddaGeometry:
    """
    Handler of algorithm and DS for the Dadda Multiplier
    """
    def __init__(self, n:int, m:int, a:int, b:int, signed:bool=False, pipeline:int=0) -> None:
        # Set Paramaters
        self.n      = n
        self.m      = m
        self.a      = a
        self.b      = b
        self.signed = signed
        self.add_id = 0
        self.ppln_id = 0

        self.lines = []

        # Derived paramaters
        self.name           = f"dadda_{n}x{m}" + ("_signed" if signed else "")
        self.width          = n + m
        self.total_dots     = n * m
        # Signed needs the top product column too since a correction bit lands there
        self.column_count   = self.width if signed else self.width - 1
        # When N != M a signed correction bit lands on a column that is already full
        self.max_height     = min(n, m) + (1 if signed and n != m else 0)
        self.d_list         = []

        # Mutable States
        self.dots  = np.zeros((2 * self.max_height, self.column_count), dtype=int)
        self.names = np.full(self.dots.shape, "", dtype=object)

        # Initialize DS
        self.get_d()
        self.init_dots()

        # Exclude d == 2 (already registered before the KSA)
        valid_d = [d for d in self.d_list if d != 2]
        num_d = len(valid_d)

        num_stages = min(pipeline, max(0, num_d - 1))
        if pipeline > num_d - 1:
            print(f"Warning: Asked for {pipeline} pipelined stages, however there are " +
                  f"only {num_d - 1} internal stages. Clamping.")

        num_slices = num_stages + 1
        q, r = divmod(num_d, num_slices)
        self.ppln_stages = [
            valid_d[(i + 1) * q + min(i + 1, r) - 1]
            for i in range(num_stages)
        ]
        self.is_ppln = num_stages > 0

    def get_d(self) -> list[int]:
        """
        Calculate the list of d-values needed for reduction
        """
        d_list = []
        d = 2
        while d < self.max_height:
            d_list.append(d)
            d = d * 3 // 2

        d_list.reverse()
        self.d_list = d_list
        return d_list

    def init_dots(self) -> None:
        """
        Initialize each dot to be the AND of a_i and b_(k-i)

        For signed (Baugh-Wooley), a dot using exactly one sign bit has negative weight, so it
        becomes a NAND and init_correction adds the constant that makes up for the inversion
        """
        for k in range(self.column_count):
            i_min = max(0, k - self.m + 1)
            i_max = min(k, self.n - 1)

            for i in range(i_min, i_max+1):
                a_bit = (self.a >> i) & 1
                b_bit = (self.b >> (k - i)) & 1
                invert = self.signed and ((i == self.n - 1) != (k - i == self.m - 1))
                result = Dot.TRUE if (a_bit & b_bit) ^ invert else Dot.FALSE

                row = i - i_min
                col = k

                if invert:
                    name = f"NAND_a{i}_b{k-i}"
                    self.lines.append(f"\twire {name} = ~(a[{i}] & b[{k-i}]);")
                else:
                    name = f"AND_a{i}_b{k-i}"
                    self.lines.append(f"\twire {name} = a[{i}] & b[{k-i}];")

                self.names[row, col] = name
                self.dots[row, col]  = result

        if self.signed:
            self.init_correction()

    def init_correction(self) -> None:
        """
        Add the Baugh-Wooley constant 2^(N-1) + 2^(M-1) + 2^(N+M-1) as dots that are always 1
        """
        constant = (1 << (self.n - 1)) + (1 << (self.m - 1)) + (1 << (self.width - 1))

        for k in range(self.column_count):
            if (constant >> k) & 1:
                row = self.height(k)
                self.dots[row, k]  = Dot.TRUE
                self.names[row, k] = "1'b1"

    def get_total(self) -> None:
        """
        Calculate the current total from the dots and assert it with the actual. Both are
        compared as N+M bit values, so a negative product is in two's complement
        """
        total = sum(
            1 << k
            for k in range(self.column_count)
            for i in range(self.dots.shape[0])
            if self.dots[i, k] == Dot.TRUE
        )
        mask = (1 << self.width) - 1
        assert total & mask == (self.a * self.b) & mask, f"got {total & mask}"

    def reduce(self, verbose:bool=False) -> None:
        """
        The reduction algorithm
        """
        if verbose:
            print(f"Initial tree (max height {self.max_height})")
            self.print_dots(True)

        for stage, d in enumerate(self.d_list, start=1):
            for i in range(self.column_count):
                while self.height(i) > d:
                    if self.height(i) == d + 1:
                        self.half_adder(i)
                    else:
                        self.full_adder(i)
                self.get_total()
            self.lines.append(f"\n\t// --- Completed D #{d}\n")

            if d in self.ppln_stages:
                self.register()

            if verbose:
                print(f"\nRound {stage}/{len(self.d_list)} (max height {d})")
                self.print_dots(True)

        if self.is_ppln: # register once at the end so KSA is right after pipe
            self.register()

        self.final_add(True)

    def write_sv(self, out_path: Path) -> None:
        """
        Write the generated module to a file
        """
        logic = "logic signed" if self.signed else "logic"

        if not self.is_ppln:
            header = [
                f"module {self.name} (",
                f"\tinput  {logic} [{self.n - 1}:0] a,",
                f"\tinput  {logic} [{self.m - 1}:0] b,",
                f"\toutput {logic} [{self.width - 1}:0] p",
                ");",
            ]
        else:
            header = [
                f"module {self.name} (",
                 "\tinput  logic clock,",
                 "\tinput  logic valid_in,\n",
                f"\tinput  {logic} [{self.n - 1}:0] a,",
                f"\tinput  {logic} [{self.m - 1}:0] b,",
                f"\toutput {logic} [{self.width - 1}:0] p,\n",
                 "\toutput logic valid_out",
                ");",
            ]

        final_pipe = [
            f"\n\tassign valid_out = valid_{self.ppln_id-1};"
        ] if self.is_ppln else []

        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(header + self.lines + final_pipe + ["endmodule"]) + "\n")

    def height(self, col: int) -> int:
        """
        Return the number of dots in column col
        """
        rows, _ = self.dots.shape

        for i in range(rows):
            if self.dots[i, col] == Dot.NONE:
                return i

        return rows

    def ha_math(self, a:Dot, b:Dot) -> tuple[Dot, Dot]: #result, carry
        """
        Returns the result and carry bit of a half-adder
        """
        x = a == Dot.TRUE
        y = b == Dot.TRUE

        s = Dot.TRUE if x ^ y else Dot.FALSE
        c = Dot.TRUE if x & y else Dot.FALSE
        return s, c

    def fa_math(self, a: Dot, b: Dot, c_in: Dot) -> tuple[Dot, Dot]: #result, carry
        """
        Returns the result and carry bit of a full-adder
        """
        x = a == Dot.TRUE
        y = b == Dot.TRUE
        z = c_in == Dot.TRUE

        s = Dot.TRUE if x ^ y ^ z else Dot.FALSE
        c = Dot.TRUE if (x & y) | (x & z) | (y & z) else Dot.FALSE
        return s, c

    def add_carry(self, col:int, carry:Dot) -> str:
        """
        Add a carry dot to the bottom of column col and return its name. A carry past the top
        column is outside of the N+M bit product, so it's dropped and the name is empty
        """
        if col >= self.column_count:
            return ""

        name = f"c_{self.add_id}"
        next_height = self.height(col)
        self.dots[next_height, col]  = carry
        self.names[next_height, col] = name
        return name

    def half_adder(self, col:int) -> None:
        """
        Alogrithm for reducing a column with a half adder. The result is added to the bottom and
        the carry is added to the column to the right
        """
        rows, _ = self.dots.shape
        in_a, in_b = self.names[0, col], self.names[1, col]

        result, carry = self.ha_math(self.dots[0, col], self.dots[1, col])
        result_height = self.height(col) - 2

        # Combine top 2 into 1 dot and move it to the bottom of the column (shift else down 2)
        for i in range(rows):
            self.dots[i, col]  = self.dots [i + 2, col] if i + 2 < rows else Dot.NONE
            self.names[i, col] = self.names[i + 2, col] if i + 2 < rows else ""

        # column to the left is col+1
        self.dots[result_height, col]  = result
        self.names[result_height, col] = f"s_{self.add_id}"

        c_out = self.add_carry(col + 1, carry)

        self.create_ha(in_a, in_b, c_out, self.add_id)
        self.add_id += 1

    def full_adder(self, col:int) -> None:
        """
        Alogrithm for reducing a column with a full adder. The result is added to the bottom and
        the carry is added to the column to the right
        """
        rows, _ = self.dots.shape
        in_a, in_b, in_c = self.names[0, col], self.names[1, col], self.names[2, col]

        result, carry = self.fa_math(self.dots[0, col], self.dots[1, col], self.dots[2, col])
        result_height = self.height(col) - 3

        # Combine top 3 into 1 dot and move it to the bottom of the column (shift else down 3)
        for i in range(rows):
            self.dots[i, col]  = self.dots [i + 3, col] if i + 3 < rows else Dot.NONE
            self.names[i, col] = self.names[i + 3, col] if i + 3 < rows else ""

        self.dots[result_height, col]  = result
        self.names[result_height, col] = f"s_{self.add_id}"

        # column to the right is col+1 and add a carry dot
        c_out = self.add_carry(col + 1, carry)

        self.create_fa(in_a, in_b, in_c, c_out, self.add_id)
        self.add_id += 1

    def print_dots(self, verbose: bool = False) -> None:
        """
        Print the grid, skipping empty rows. Column 0 is on the left.
        """
        symbols = {Dot.NONE: " ", Dot.FALSE: "F", Dot.TRUE: "T", Dot.CARRY: "C"}

        for row in self.dots:
            s = ""
            for d in row:
                if verbose:
                    c = symbols[d]
                else:
                    c = " " if d == Dot.NONE else "*"
                s += f"{c} "

            if s.strip():
                print(f"[ {s}]")

    def create_ha(self, in_a:str, in_b:str, c_out:str, adder_id:int) -> None:
        """
        Creates the system verilog code for a half adder and adds it to the line
        """
        s = f"s_{adder_id}"
        self.lines.append(f"\twire {s}, {c_out};" if c_out else f"\twire {s};")
        self.lines.append(f"\thalf_adder u_{adder_id} (.a({in_a}), .b({in_b}),"+
                          f" .sum({s}), .cout({c_out}));"
                         )

    def create_fa(self, in_a:str, in_b:str, in_c:str, c_out:str, adder_id:int) -> None:
        """
        Creates the system verilog code for a full adder and adds it to the line
        """
        s = f"s_{adder_id}"
        self.lines.append(f"\twire {s}, {c_out};" if c_out else f"\twire {s};")
        self.lines.append(f"\tfull_adder u_{adder_id} (.a({in_a}), .b({in_b}), .cin({in_c}),"+
                            f" .sum({s}), .cout({c_out}));"
                             )

    def register(self) -> None:
        """
        Register all current wires in dot state
        """
        row, column = self.dots.shape

        avoid = ["", "1'b1", "1'b0"]

        declarations = [f"\tlogic valid_{self.ppln_id};"]

        if self.ppln_id == 0:
            assigns = [f"\t\tvalid_{self.ppln_id} <= valid_in;"]
        else:
            assigns = [f"\t\tvalid_{self.ppln_id} <= valid_{self.ppln_id-1};"]

        for r in range(row):
            for c in range(column):
                if self.names[r,c] in avoid:
                    continue
                declarations.append(f"\tlogic reg_{self.names[r,c]};")
                assigns.append(f"\t\treg_{self.names[r,c]} <= {self.names[r,c]};")
                self.names[r,c] = f"reg_{self.names[r,c]}"
        self.lines.extend(declarations)
        self.lines.append(f"\talways_ff @( posedge clock) begin : Pipe_{self.ppln_id}")
        self.lines.extend(assigns)
        self.lines.append("\tend\n")

        self.ppln_id += 1

    def final_add(self, use_ksa:bool=False) -> None:
        """
        Add the last two rows to get the product!
        """
        width = self.width

        for r in range(2):
            bits = [self.names[r, k] or "1'b0" for k in range(self.column_count)]
            bits += ["1'b0"] * (width - self.column_count)
            bits.reverse() # highest bits need to be first
            self.lines.append(
                f"\twire [{width-1}:0] row_{r} = {{{', '.join(bits)}}};"
            )

        if not use_ksa:
            self.lines.append("\tassign p = row_0 + row_1;")
        else:
            self.lines.extend([
                "\tkogge_stone_adder #(",
                f"\t\t.WIDTH({width})",
                "\t) u_ksa (",
                "\t\t.a(row_0),",
                "\t\t.b(row_1),",
                "\t\t.cin(1'b0),",
                "\t\t.sum(p),",
                "\t\t.cout()",
                "\t);",
            ])


def check_operand(name:str, value:int, width:int, signed:bool) -> bool:
    """
    Checks that value can be represented in width bits, printing the valid range if it can't
    """
    low  = -(1 << (width - 1)) if signed else 0
    high = (1 << (width - 1)) - 1 if signed else (1 << width) - 1

    if low <= value <= high:
        return True

    kind = "signed" if signed else "unsigned"
    print(f"Number {name} ({value}) must be in [{low}, {high}] for {width} bit {kind}")
    return False

def check_args(n:int, m:int, a:int, b:int,
               signed:bool=False, pipeline:int=0) -> Optional[DaddaGeometry]:
    """
    Checks the parsed arguments for any logical errors and returns an intialized Dadda class
    """
    # Check that widths are positive
    if n <= 0 or m <= 0:
        print(f"Args N ({n}) and M ({m}) must pe positive")
        return None

    # Check that each number can fit in the provided widths
    if not check_operand("A", a, n, signed) or not check_operand("B", b, m, signed):
        return None

    if pipeline < 0:
        print(f"Arg pipeline ({pipeline}) must be a non-negative number")
        return None

    return DaddaGeometry(n, m, a, b, signed, pipeline)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Returns the system verilog for NxM dadda multiplier"
    )
    parser.add_argument("N", help="Width of N", type=int)
    parser.add_argument("M", help="Width of M", type=int)
    parser.add_argument("A", help="Number A of width N", type=int)
    parser.add_argument("B", help="Number B of width M", type=int)

    parser.add_argument("--signed", help="Treat A and B as two's complement", action="store_true")

    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Print the dot tree before reducing and after each round")

    parser.add_argument("-o", "--output", type=Path, default=Path("generated_rtl"),
                        help="Output directory, or a file path ending in .sv "
                             "(default: %(default)s)")

    parser.add_argument("-p", "--pipeline", type=int, default=0,
                        help="Number of stages to pipeline the adder")

    args = parser.parse_args()

    geometry = check_args(args.N, args.M, args.A, args.B, args.signed, args.pipeline)

    if geometry is None:
        exit(1)
    else:
        geometry.reduce(args.verbose)

        path = args.output
        if path.suffix != ".sv":
            path = path / f"{geometry.name}.sv"
        path.parent.mkdir(parents=True, exist_ok=True)

        geometry.write_sv(path)
        print(f"Wrote {path}")
