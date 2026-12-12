# Branch rules for the stock control team

The integration branch is main. Render follows main after CI passes. These are team rules, not GitHub branch protection settings.

1. Start from current main. Create one branch per backlog item, for example feature/US-06-product or fix/US-07-tax-number. Keep generated databases and environment secrets out of Git.
2. Link the [Trello card](https://trello.com/b/ik8fPl3k/cse305-supermarket-stock-control-agile) in the pull request. Include acceptance criteria, a test summary and any schema impact.
3. Open a pull request targeting main. Another developer must review the change. Resolve comments and obtain approval on the latest revision. Do not merge a failing test job.
4. Squash merge after review. Do not force-push or delete main. Use a revert pull request to roll back a change.
5. Check CI on main and the Render HTTPS demo. Record verification on the card before moving it to Done. Never post credentials on the public board.
