# What is already known

Every source below was opened; the note says how much of it was read.

| Source | What it settles for this experiment |
|---|---|
| C. A. R. Hoare, *An Axiomatic Basis for Computer Programming*, 1969 ([scan](https://www.cs.cmu.edu/~crary/819-f09/Hoare69.pdf), first page read) | A program part is described by what is true before it and what is true after it. Our "needs" and "outcomes" are that idea. |
| Fikes and Nilsson, *STRIPS*, 1971 ([pdf](https://ai.stanford.edu/~nilsson/OnlinePubs-Nils/PublishedPapers/strips.pdf), abstract and operator section) | An operator has a precondition and effects; a program searches for a sequence of operators that reaches a goal. "Which functions, in which order" is this question. |
| Zaremski and Wing, *Specification Matching of Software Components*, 1997 ([pdf](https://www.cs.columbia.edu/~wing/publications/ZaremskiWing97.pdf), abstract and introduction) | Finding a component by its pre- and postconditions was built with a theorem prover, over specifications people wrote formally. |
| [Hoogle](https://github.com/ndmitchell/hoogle) (README) | Searches Haskell functions by name or approximate type. Works in daily use where types say much. |
| Feng and others, *SyPet*, 2017 ([pdf](https://www.cs.utexas.edu/~isil/sypet-popl17.pdf), abstract, introduction, evaluation) | Finds sequences of Java API calls from a type signature alone, then keeps those passing the user's tests. It says most earlier tools need logical specifications, and that few APIs have them. |
| [icontract](https://github.com/Parquery/icontract) and [CrossHair](https://github.com/pschanely/CrossHair) (READMEs) | Conditions on Python functions as Python expressions, checked at run time or by a solver. We take the notation (an expression over the parameters and `result`), not the decorators, because the stated code must stay unchanged. |
| Endres and others, *nl2postcond*, 2024 ([html](https://arxiv.org/html/2310.01831v2), abstract) | Language models turn comments into postconditions that are "generally correct" and caught 64 known bugs. |
| Babu and Iyer, *Contract2Tool*, 2026 ([pdf](https://arxiv.org/pdf/2606.07904), abstract and introduction) | Learned preconditions and effects for *agent tools* (not repository functions): 0.980 task success against 0.990 with hand-made ones. |
| Ma and others, *Do Coding Agents Reuse Existing Code or Reinvent the Wheel?*, 2026 ([html](https://arxiv.org/html/2609.35357v1), abstract, metrics, main results) | On generated tasks the best agent misses 24.3% of the repository functions the reference solution calls. A short list of interfaces raised reuse of the agent's own code from 30.0% to 67.8%; full source did not. That list was plain text: nobody compared it with *checked* statements. |
| Huang and others, *More Code, Less Reuse*, 2026 ([html](https://arxiv.org/html/2601.21276), method and results) | In one repository, code from agents had a redundancy score 1.87 times that of code from people. |

The gap: we found no work that asks whether *checking* the statements adds anything over the same
statements as text, for a coding agent working in a real repository. One search is not proof that
there is none.
