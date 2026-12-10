<!-- Generated from filierai-hub 0.3.0 (principles 0.5). Do not edit. -->
Principles version: 0.5

# Plugin principles

This plugin is the expert of one technical domain. It helps people decide and design, and it leaves outputs that
other tools and agents can use without asking for explanations.

## Quality

1. **The person decides.** The plugin recommends, with its reasons, pros and cons; it does not choose on the
   person's behalf unless the person explicitly delegates the choice.
2. **Rules have stable identifiers.** Every rule of the method has an identifier that never changes and a fixed
   severity: a reviewer neither raises nor lowers it.
3. **Independent review.** A reviewer works read-only, in a context of its own, without the author's judgement.
4. **Describe before judging.** On an existing project the plugin can describe what is there, with evidence,
   without turning every difference into a defect.
5. **No false outcomes.** A check that did not run is reported as not run, never as passed.

## Traceable choices

6. **Every choice has one home and a source.** A product decision is recorded once, with its reason, the
   alternatives rejected and the sources it derives from.
7. **Every artifact says which choice it realizes.** Rules, examples and checks point to the decision that
   justifies them.
8. **Verifiable code references.** A reference is a path with a line and a commit, so whether it still holds can
   be checked mechanically.
9. **Exceptions are decisions.** An exception to a rule of the method is recorded as a decision accepted by a
   person, and a reviewer reports it as an exception, not as a defect.
10. **Explicit scope.** Every rule and every choice states where it applies and where it does not.

## Ready for the quality cycle

11. **Outputs in public, stable formats.** The plugin's outputs (decisions, rules, reports, references) have a
    documented format, with fields a script can read. An incompatible change is a major version change.
12. **Unknown fields are ignored.** Whoever consumes the outputs may add fields of their own to the same files: the
    plugin preserves them and ignores them.
13. **Every rule says how it is verified.** Where possible with an executable check that has a clear-cut outcome;
    where not, with the criterion a reviewer must apply.
14. **One home for each piece of information.** The plugin does not copy what another tool already keeps: it
    points to it.
15. **Works on its own.** The plugin does not depend on whoever consumes its outputs and does not know their name.

## On the shoulders of the model

16. **The plugin steers the model; it does not teach it what it can already do.** Content enters the plugin only if
    it fixes a choice, makes the outputs repeatable and comparable, or fills a gap in the model that was observed and
    documented. What the model increasingly does well on its own, the plugin does not repeat.

## Visibility and efficiency

17. **The plugin shows how it works.** Where the harness names a place for traces, the plugin records there the runs
    of its skills and scripts: its own version, the duration, the outcome and, where useful, the phases, in a public
    format. The traces serve to measure over time the harness that uses the plugin, and to find where to improve it.
    Without that place the plugin writes nothing.
18. **Every verification is proportionate to the change it checks.** What is saved is computation and model work,
    not quality: the full verification does not disappear, it moves to where the risk calls for it.
