# Results, two sets of ten invented protocols

## First set, Gemini's ten

* checker/FIRST_SCORE.md: the blind score, and the one that counts. **4 pass, 6 partial, 0 fail**
* checker/SECOND_SCORE.md: after fixes made with the misses in view, so not blind. 5 pass, 5 partial, 0 fail
* SCORING.md, SCORING.sha256: the pass rule, locked before the first run
* checker/sealed_checker.py is Gemini's, unchanged. checker/score.py, the judge around it, is ours
* programs_v2/, practice_v2/, LOCK_V2.sha256: the changed programs behind the second score

README.md and NOTES.md are part of the first lock and stay as they were. NOTES.md is wrong on one point: CHORD-2 can lose a message after about 11 equal bits at 1% clock error, not 5 or 6 equal bytes.

## Second set, DeepSeek's ten (P01 to P10)

* set2/checker/FIRST_SCORE.md: the blind score. **9 pass, 1 partial, 0 fail**
* set2/SCORING.md, set2/SCORING.sha256: the pass rule, the scorer and DeepSeek's code, locked before the first run
* set2/LOCK.sha256: the programs, locked before DeepSeek's code was opened
* set2/README.md and set2/NOTES.md are part of that lock and were written before the score

The two scores can't be compared line by line. Gemini's rule was 15% per level, DeepSeek's is 40 ns per edge, and DeepSeek's specs say who waits for whom, which Gemini's often left open.

A third AI, ChatGPT, was asked for ten too. Its specs were faulty and cut off. They were dropped before any program was written.
