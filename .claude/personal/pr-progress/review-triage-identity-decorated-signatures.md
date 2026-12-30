### Plan
- Read a signature through a decorator the commit defines as an identity, or, since #324 merged in, as returning a forwarding wrapper.
### Done
- f93f0fdbc: merged main, which has #311 and #319; the test keeps both added samples.
- 50524fd6b: #324's rebound_names reads BoundName, which main now yields.
### Next
- Read CI of 50524fd6b, then wait for a review.
