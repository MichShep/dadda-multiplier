# Dadda Multiplier Generator

A Python script that generates SystemVerilog for an N x M [Dadda multiplier](https://en.wikipedia.org/wiki/Dadda_multiplier), signed (Baugh-Wooley) or unsigned. The final addition uses a Kogge-Stone adder.

## Setup

```
pip install -r requirements.txt
```

Running the tests also needs [Verilator](https://www.veripool.org/verilator/).

## Generate
The script can work for any positive size of `N` and `M` bits.

`A` and `B` are example operands used to check the reduction in Python. They don't change the generated module, so any value that fits in `N` and `M`, respectively, work.

To invoke generation you can use the makefile:

```
make gen N=16 M=12 SIGNED=0
```

Or call the script directly:

```
python3 scripts/dadda.py N M A B [--signed] [-v] [-o OUTPUT]
```

`OUTPUT` is a directory or a `.sv` file path, and defaults to `generated_rtl`.

`-v`/`--verbose` prints the dot tree before reducing and after each round. `T` and `F` are the value of each dot for the given `A` and `B`, and column 0 (the LSB) is on the left. In most explinations the LSB is on the right, so keep that in mind.

The generated module needs the same adder modules in `rtl/`. Any changes to those modules i/o or name would require `scripts/dadda.py` to be updated.

## Test

```
make test                     # 33x33 signed
make test N=8 M=8 SIGNED=0    # another size
```

Waveforms are written to `output/`.

## Integration Note

This was made for RV32IM, and for those in a similar situation generate it with 1 + the max word size for `N` and `M` (i.e. 33x33 for 32bit words) with the signed flag. From this, it will create a 66bit result and you can use the table below to get the correct output:

| Instruction | `a[32]`   | `b[32]`   | Result     |
| ----------- | --------- | --------- | ---------- |
| `MUL`       | any       | any       | `p[31:0]`  |
| `MULH`      | `rs1[31]` | `rs2[31]` | `p[63:32]` |
| `MULHSU`    | `rs1[31]` | `0`       | `p[63:32]` |
| `MULHU`     | `0`       | `0`       | `p[63:32]` |


## Usage

Please use this and credit would be appreciated but not needed. Please report any bugs/issues!
