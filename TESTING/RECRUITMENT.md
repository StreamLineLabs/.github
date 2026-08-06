# Tester Communication Templates

Use these templates so interest collection, invitations, and active test updates
do not contradict the release manifest.

## Interest Announcement

> We are preparing a structured Streamline release-candidate testing program.
> Tester interest is open, but executable builds are not ready yet.
>
> We are looking for first-time users, SDK developers, desktop users, and
> Docker/Kubernetes operators across macOS, Linux, and Windows.
>
> Read the tester program and submit the **Tester Interest** form:
> https://github.com/streamlinelabs/.github/issues/new/choose
>
> Please do not install unversioned builds or share private environment details.
> Selected testers will receive a versioned manifest, checksums, assigned
> scenarios, and a fixed test window after the entry gate is complete.

## Execution Invitation

Send this only when `release-candidate.json` is marked `ready`.

> You are invited to test Streamline **<release-candidate>** from
> **<starts-at>** through **<ends-at>**.
>
> Assigned track: **<track>**  
> Assigned scenarios: **<scenario-ids>**  
> Release manifest: **<manifest-url>**  
> Known issues: **<known-issues-url>**
>
> Verify every checksum before installation and use only disposable environments
> with synthetic data. Submit one consolidated report if all scenarios pass.
> Submit one separate report per distinct defect.
>
> Report security issues privately through the security policy. Never paste
> credentials, certificates, production payloads, or private URLs into an issue.

## Daily Testing Update

> **Streamline tester update - <date>**
>
> Release candidate: **<release-candidate>**  
> Testing status: **<active / partially paused / paused>**
>
> New known issues:
> - <issue and affected scenarios>
>
> Fixes ready for retest:
> - <issue, replacement build, exact retest scenario>
>
> Coverage still needed:
> - <platform / SDK / scenario>
>
> Do not switch builds unless the manifest or a maintainer names the exact
> replacement build and checksum.

## Test Window Closure

> Testing for **<release-candidate>** is closed.
>
> Completed coverage: **<coverage-summary-url>**  
> Release decision: **<ship / replace candidate / cancel>**  
> Deferred known issues: **<known-issues-url>**
>
> Thank you to every tester who submitted reproducible, sanitized feedback.

