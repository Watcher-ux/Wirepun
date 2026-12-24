# The twenty invented protocols, and how to rerun them

I asked other AIs to invent wire protocols that nobody had seen before, then had programs written for them on the frozen chip (commit 345da4c). The programs were locked by hash before the code that checks them was opened.

| Set | Specs | First score | Details |
|---|---|---|---|
| Gemini's ten | [SPECS_6.md](SPECS_6.md), [SPECS_4.md](SPECS_4.md) | 4 pass, 6 partial, 0 fail | [checker/FIRST_SCORE.md](checker/FIRST_SCORE.md) |
| DeepSeek's ten | [SPECS_SET2.md](SPECS_SET2.md) | 9 pass, 1 partial, 0 fail | [set2/checker/FIRST_SCORE.md](set2/checker/FIRST_SCORE.md) |

The first score is the one that counts. After fixes made with the misses in view, Gemini's ten score 5 pass and 5 partial. That one is not blind and is kept apart in [checker/SECOND_SCORE.md](checker/SECOND_SCORE.md). The two sets can't be compared: DeepSeek's specs were clearer, and the timing rules differ.

## Limits

* It is all simulation, and the same AI wrote the programs, the pass rule and the comparison. The specs and the correct signals are Gemini's and DeepSeek's own.
* Gemini corrected four unclear specs before any program for them was written.
* CHORD-2, PINGPONG-1 and ECHO-CRC-1 need the message length told beforehand.
* Three points of DeepSeek's specs were clarified on my side before any program was written, and it hasn't confirmed them. It corrected its own code twice before any run, after the mistakes were pointed out, and it didn't finish its judge.
* With every edge off by the full 40 ns that DeepSeek's specs allow, P02 and P07 lose about 1 message in 8 when listening.
* I asked ChatGPT for ten as well. Its specs were faulty and cut off, so I dropped them before any program was written.

## Rerun it

You need Verilator and Python 3 (on Ubuntu 24.04: `apt install verilator`). From the top folder of this repo:

```sh
export LAB_B=$PWD
sh invented_test/practice/build.sh                                      # the chip, for Gemini's ten
python3 invented_test/checker/score.py 1 talk /tmp/1_talk.json          # number 1 to 10, talk or listen
sh invented_test/set2/practice/build.sh                                 # the chip, for DeepSeek's ten
python3 invented_test/set2/checker/score2.py 1 talk /tmp/p01_talk.json  # number 1 to 10, talk or listen
```

Compare the result with the stored one, `checker/first_score/1_talk.json` or `set2/checker/first_score/p01_talk.json`. The messages are fixed, so a rerun repeats the same test.

To check that nothing changed since the locks:

```sh
cd invented_test
sha256sum -c LOCK.sha256 LOCK_V2.sha256 SCORING.sha256 SPECS_SET2.sha256
cd set2 && sha256sum -c LOCK.sha256 SCORING.sha256
```

## Whose work is what

`checker/sealed_checker.py` is Gemini's, unchanged. `set2/checker/as_sent/` holds DeepSeek's code as it came, and `set2/checker/deepseek_checker.py` is the version that was run. The specs are their own text, plus the three clarifications marked in `SPECS_SET2.md`. Claude (Anthropic) wrote the programs, the benches and the two scorers.
