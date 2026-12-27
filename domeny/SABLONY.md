# Templates of domain rules

A domain rule written as a spec names who it is about (`for`, a selector) and what must hold (`must`, a
constraint) or that it must not exist (`must_not: exist`). The program writes the SHACL shape, the reading
(one English sentence, for the author to confirm) and the default message and hint (`opmvalid/sablony.py`).

```yaml
rules:
  - id: LIB-001
    text: "Every process must yield something."
    spec:
      for: {kind: process}
      must: {link: result, min: 1}
    severity: E
    tests:
      - ok: |
          Lending consumes Book.
          Lending yields Loan Record.
      - fail: |
          Lending consumes Book.
          Lending affects Catalog System.
        findings: 1
```

Below: the meaning of every field, then 147 specs with their readings and 341 models, each with
the number of reports the rule gives on it. The models are valid by ISO 19450, so a report is the rule at
work. The specs and models are those of `testy/domena/sablony.txt`, which `testy/test_domena.py` runs.

## Contents

- [Meaning of the fields](#meaning-of-the-fields)
- [link count](#link-count)
- [link only](#link-only)
- [exists](#exists)
- [forbid](#forbid)
- [property](#property)
- [name](#name)
- [has, has_not (when, then)](#has-has_not-when-then)
- [is_a, instance_of (structural things have no kind: kind thing)](#is_a-instance_of-structural-things-have-no-kind-kind-thing)
- [part_of, feature_of (with inheritance, not a part of a part)](#part_of-feature_of-with-inheritance-not-a-part-of-a-part)
- [in (OPDs)](#in-opds)
- [links: state, modifier](#links-state-modifier)
- [the same selectors in exists (SPARQL)](#the-same-selectors-in-exists-sparql)
- [states](#states)
- [a state as the focus](#a-state-as-the-focus)
- [transitions: a state entered / left by processes](#transitions-a-state-entered--left-by-processes)
- [inheritance of procedural links (ISO 10.3.4.2)](#inheritance-of-procedural-links-iso-10342)
- [structure (things only in structural sentences have no kind: kind thing)](#structure-things-only-in-structural-sentences-have-no-kind-kind-thing)
- [structure conditions](#structure-conditions)
- [order of subprocesses (strictly: parallel ones break before / after / first / last)](#order-of-subprocesses-strictly-parallel-ones-break-before--after--first--last)
- [flow of objects in an in-zoom (a use before a later or parallel yield; an effect is left to the norm)](#flow-of-objects-in-an-in-zoom-a-use-before-a-later-or-parallel-yield-an-effect-is-left-to-the-norm)
- [OPDs (need OPD paragraphs; without them not checked)](#opds-need-opd-paragraphs-without-them-not-checked)
- [subprocess_of (the subprocesses of an in-zoom; not parts)](#subprocess_of-the-subprocesses-of-an-in-zoom-not-parts)
- [position (first, last) and parallel subprocesses of an in-zoom](#position-first-last-and-parallel-subprocesses-of-an-in-zoom)
- [links counted in SPARQL: change, invocation, exception](#links-counted-in-sparql-change-invocation-exception)
- [comparison of two numbers (more_than, fewer_than, as_many_as, at_least_as_many_as, at_most_as_many_as)](#comparison-of-two-numbers-more_than-fewer_than-as_many_as-at_least_as_many_as-at_most_as_many_as)
- [name relations (letter case ignored; a feature by its own name)](#name-relations-letter-case-ignored-a-feature-by-its-own-name)
- [shown in OPDs (shown_in: labels or parent; needs OPD paragraphs)](#shown-in-opds-shown_in-labels-or-parent-needs-opd-paragraphs)
- [cycles of invocation links (2 to 5 processes; a process that invokes itself is not counted)](#cycles-of-invocation-links-2-to-5-processes-a-process-that-invokes-itself-is-not-counted)

## Meaning of the fields

```text
Templates of domain rules: a rule written as a spec becomes a SHACL shape, its reading (one unambiguous English
sentence written back from the spec, for the author to confirm) and its default message and hint. The meaning of
each template is fixed, so the same spec always gives the same shape.

  spec:
    for:  <selector>                       who the rule is about
    must: <constraint>      or      must_not: exist

Selector (all its fields hold together): kind (process, object, thing, link, model); name (a name or a list of
names); name_matches (a regular expression on the whole name); term (a selector named in the terms of the set);
essence (physical, informatical); affiliation (systemic, environmental); human (true, false; objects only);
is_a X (X or a specialization of X, over any number of levels); instance_of X (an instance of X or of a
specialization of X); part_of X, feature_of X (a part or a feature of X: of X itself, of a specialization or an
instance of X, or inherited by X from its general or class; not a part of a part); subprocess_of X (kind
process: a subprocess of the in-zoom of X, "X zooms into A and B"; not a part, not inherited); position (kind
process: first or last, a subprocess with no other subprocess of its in-zoom before / after it; all parallel
subprocesses of the first step are first); parallel (kind process: true = a subprocess that shares its step with
another subprocess of its in-zoom, false = a process that does not); feature (true = exhibited by a thing,
false = not, attribute / operation = exhibited by a thing in this role); in (an OPD label
such as SD, a
list of labels, or leaf = an OPD without a refinement; a thing shown in it, a link written in it; needs OPD
paragraphs); has, has_not (a condition: a link {link: K, with: <selector>, min: n} for a process or an object, or
a state condition {states: [names]}, {states_min: n}, {state_marked: initial | final | default} for an object or a
thing; not inside another condition); for kind link also link (its kind, below), object, process (selectors of its
ends; procedural links only), state (a state the link names: a state-specified link or the from / to state of a
change) and modifier (event, condition, none); for kind state (a declared state) also of (a selector of its object
or attribute) and initial, final, default (true or false: the state is marked so); for kind opd (an OPD paragraph;
needs OPD paragraphs) name (its label: SD, SD1, …), leaf (true: without a refinement) and refinement
(in-zooming, unfolding or any: an OPD made by refining a thing: the OPD of an in-zoom sentence, or the child OPD of
a refinement sentence "SD is refined by in-zooming / unfolding P in SD1").

Constraints (the focus is the thing or link the rule is about):
  {link: K, min: n, max: m}              number of different things linked to the focus by links of kind K
  {link: K, with: <selector>, min, max}  the same, counting only the things of the selector
  {link: K, only: <selector>}            every thing linked to the focus by links of kind K is of the selector
  {exists: <selector>, min, max}         (for kind model) number of different things of the selector
  {essence: …, affiliation: …}           property of the focus
  {human: true | false}                  the focus is (not) in the list of humans
  {name_matches: re}, {name_words_max: n}, {name_starts_with: [words]}   name of the focus (also of a state)
  {name_contains_name_of: R}, {name_starts_with_name_of: R}, {name_ends_with_name_of: R}   (process, object,
                                         thing) the name contains / starts / ends with the name of a related thing
                                         R: {link: K} (a thing linked to it by K; process, object), exhibitor (the
                                         thing that exhibits it), whole (the thing it is a part of), general (its
                                         general), zoomed (the in-zoomed process of a subprocess); letter case
                                         ignored; a feature's own name ("Price" of "Price of Order"); {link: K}: no
                                         linked thing = a report; exhibitor, whole, general, zoomed: only things
                                         that have one
  {no_similar_name: true | final_s | case | [final_s, case]}   (process, object, thing) no other thing of its
                                         kind has a name that differs only by a final s / es (true: or by letter
                                         case); reported at the singular / at the first name in alphabetical order
  {states: [names]}                      (object, thing) has at least these states (each missing one reported)
  {states_only: [names]}                 has no other states (each other one reported)
  {states_min: n, states_max: m}         number of its states
  {state_marked: initial | final | default}   one of its states is marked so
  {entered: true | <selector>}, {left: …}   (state) some process (of the selector) enters it: it is the to state of a
                                         change or a result is in it ("yields s O"; a result without a state enters
                                         the initial state); leaves it: the from state of a change or a consumption
                                         in it ("consumes s O"; a consumption without a state leaves any state)
  {entered_only: <selector>}, {left_only: …}   (state) every process that enters / leaves it is of the selector
  comparison of two numbers, with one of more_than, fewer_than, as_many_as, at_least_as_many_as,
  at_most_as_many_as (and no min, max, with, only):
    {link: K, more_than: K2}             (process, object) things linked by K links against things linked by K2
    {exists: <selector>, more_than: <selector>}   (model) things of the two selectors
    {shows: <selector>, more_than: <selector>}    (OPD) things of the two selectors shown in it
  {exhibits: [names]}, {attributes: [names]}, {operations: [names]}   has these features (any, attributes,
                                         operations; may be combined; each missing one reported)
  {exhibits_only: [names]}               has no other features (each other one reported)
  {consists_of: <selector>, min, max}    number of different parts of the selector (a multiplicity such as
                                         "4 Wheels" is not counted: it is one part)
  {consists_only: [names]}               has no other parts (each other one reported)
  {is_a: X}, {instance_of: X}            is X or a specialization of X; is an instance of X (or of a specialization)
  {before: <selector>}, {after: …}       (process) comes before / after every process of the selector of the same
                                         in-zoom (strictly: parallel ones break it; silent outside a common in-zoom)
  {first: true}, {last: true}            no other subprocess of its in-zoom comes before / after it or in parallel
  {no_use_before_yield: true | K | [K]}  (process) uses no object that a later or parallel subprocess of its in-zoom
                                         yields; use = consumption, instrument or agent link (true: all three; K:
                                         only these kinds), not a link with the condition modifier; an effect
                                         before a later yield is left to the norm (it reports it)
  {shows: <selector>, min, max}          (OPD) number of different things of the selector shown in it
  {refined: in-zoomed | unfolded | any}  (process, object, thing) is refined so
  {shown_in: [labels] | parent}          (process, object, thing) is shown in each of these OPDs (an OPD missing
                                         in the model is not checked) / in the parent OPD of every OPD it is shown
                                         in; needs OPD paragraphs
  {no_cycle: invocation}                 (process) is on no cycle of invocation links through other processes (of 2
                                         to 5 processes; a process that invokes itself, a loop, is not counted)
  must_not: exist                        no thing, link or state of the selector (reported at each one)
Kinds K of a link: consumption, result, effect, change (an effect with states), agent, instrument, and the groups
transforming (consumption, effect, result), enabling (agent, instrument) and procedural (every procedural link);
for kind link also invocation, exception, the structural kinds aggregation, exhibition, generalization,
classification, tagged, structural, and any.
Link counts also for change (a process changes objects; an object is changed by processes), invocation / invoked
(a process invokes / is invoked by processes) and exception / handles_exception (a process has a time exception
handled by a process / handles one of a process); these are counted in SPARQL.
Features and parts include those inherited from generals and classes (ISO 10.3.4.2). A condition (has, has_not)
can also be a structure condition: {exhibits | attributes | operations: [names]}, {consists_of: <selector>, min: n}.
Without min and max, min is 1.

Meaning: a link of a thing counts once even when it is written in several OPDs (the role properties of the RDF
are one per pair of things); a thing has the procedural links of its generals too (ISO 10.3.4.2), not those of its
class; a process does not satisfy a rule by a link of its subprocess or of the process it refines; a change link is
an effect link; things known only from structural sentences have no kind and are left out by kind process and kind
object (kind thing takes them). The states of a thing are its declared states and, for an attribute, the declared
values of the attribute of the same name of its exhibitor's generals and classes; the states of an object are not
inherited (ISO 10.3.4.2, as the rule OPM-9-036 of the norm).
```

## link count

`{for: {kind: process}, must: {link: result, min: 1}}`

> Every process yields at least one object (result link).

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending affects Catalog System.
// a subprocess is a process of its own: Checking yields nothing, its parent Lending and Recording do
== 1 report
OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record.
```

</details>

`{for: {kind: process}, must: {link: agent, max: 1}}`

*the same agent written in SD and in SD1 is one agent*

> Every process is handled by at most one object (agent link).

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Lending
SD: Lending
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Lending.
Checking consumes Book.
Checking yields Card.
Recording consumes Card.
Recording yields Loan Record.
== 1 report
Clerk handles Lending.
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: object, name: Loan Record}, must: {link: result, min: 1}}`

*the focus is an object of the given name*

> Every object named "Loan Record" is yielded by at least one process (result link).

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Loan Record.
Lending yields Receipt.
```

</details>

`{for: {kind: process}, must: {link: result, with: {name: Loan Record}}}`

> Every process yields at least one object named "Loan Record" (result link).

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Receipt.
```

</details>

`{for: {kind: process}, must: {link: result, with: {name_matches: ".* Record"}}}`

*name_matches is a pattern on the whole name*

> Every process yields at least one object whose name matches ".* Record" (result link).

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Record Book.
```

</details>

`{for: {kind: process}, must: {link: instrument, min: 1, max: 1}}`

> Every process requires exactly one object (instrument link).

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending requires Catalog System.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending requires Catalog System.
Lending requires Card Reader.
Lending yields Loan Record.
```

</details>

`{for: {kind: process}, must: {link: transforming, min: 2, max: 3}}`

> Every process transforms between 2 and 3 objects (transforming link).

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending affects Book.
Lending requires Catalog System.
== 1 report
Lending consumes Book.
Lending consumes Card.
Lending yields Loan Record.
Lending yields Receipt.
```

</details>

`{for: {kind: object, name: Catalog System}, must: {link: enabling, min: 1}}`

*an agent link is an enabling link too*

> Every object named "Catalog System" enables at least one process (enabling link).

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending requires Catalog System.
Lending yields Loan Record.
== 0 reports
Catalog System handles Lending.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending affects Catalog System.
```

</details>

`{for: {kind: process}, must: {link: procedural, min: 3}}`

> Every process is linked with at least 3 objects (procedural link).

<details><summary>Models</summary>

```
== 0 reports
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: process}, must: {link: consumption, max: 0}}`

> Every process consumes no object (consumption link).

<details><summary>Models</summary>

```
== 0 reports
Lending affects Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: object, term: Record}, must: {link: result, min: 1}, terms: {Record: {kind: object, name_matches: ".* Record"}}}`

*the focus chosen by a term of the set*

> Every object of the term "Record" is yielded by at least one process (result link).

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Loan Record.
Lending yields Receipt.
```

</details>

`{for: {kind: object, human: true}, must: {link: agent, min: 1}}`

*the focus chosen by the list of humans*

> Every human object handles at least one process (agent link).

<details><summary>Models</summary>

```
== 0 reports | humans=Librarian
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
== 1 report | humans=Librarian, Clerk
Librarian handles Lending.
Lending consumes Book.
Lending yields Clerk.
```

</details>

## link only

`{for: {kind: object, name: Book}, must: {link: effect, only: {kind: process, name: Lending}}}`

> Every object named "Book" is affected only by processes named "Lending" (effect link).

<details><summary>Models</summary>

```
== 0 reports
Lending affects Book.
Lending yields Loan Record.
== 1 report
Returning affects Book.
Returning yields Receipt.
// a change link is an effect link
== 1 report
Book can be available or lent.
Returning changes Book from lent to available.
Returning yields Receipt.
```

</details>

`{for: {kind: process}, must: {link: consumption, only: {kind: object, essence: physical}}}`

*the focus without a condition (sh:node at the top: pySHACL nests the inner result in sh:detail, one report)*

> Every process consumes only physical objects (consumption link).

<details><summary>Models</summary>

```
== 0 reports
Blank is physical.
Shaping consumes Blank.
Shaping requires Drawing.
Shaping yields Part.
== 1 report
Blank is physical.
Shaping consumes Blank.
Shaping consumes Drawing.
Shaping yields Part.
```

</details>

## exists

`{for: {kind: model}, must: {exists: {kind: process, name: Returning}}}`

> The model contains at least one process named "Returning".

<details><summary>Models</summary>

```
== 0 reports
Returning consumes Loan Record.
Returning yields Receipt.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
// an object named Returning is not a process
== 1 report
Lending consumes Returning.
Lending yields Receipt.
```

</details>

`{for: {kind: model}, must: {exists: {kind: object, essence: physical}, min: 2}}`

> The model contains at least 2 physical objects.

<details><summary>Models</summary>

```
== 0 reports
Book is physical.
Shelf is physical.
Lending consumes Book.
Lending affects Shelf.
Lending yields Loan Record.
Lending requires Catalog System.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: process}, max: 1}}`

> The model contains at most one process.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
Returning consumes Loan Record.
Returning yields Receipt.
```

</details>

`{for: {kind: model}, must: {exists: {kind: thing, name: [Shelf, Bookcase]}}}`

*kind thing takes a thing known only from a structural sentence (no kind), kind object does not*

> The model contains at least one thing named "Shelf" or "Bookcase".

<details><summary>Models</summary>

```
== 0 reports
Library consists of Shelf.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: object, name: Shelf}}}`

> The model contains at least one object named "Shelf".

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending affects Shelf.
Lending yields Loan Record.
== 1 report
Library consists of Shelf.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

## forbid

`{for: {kind: link, link: instrument}, must_not: exist}`

> No instrument link is allowed.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Request.
Lending requires Catalog System.
Lending yields Loan Record.
// every sentence with such a link is reported
== 3 reports
OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record.
```

</details>

`{for: {kind: link, link: consumption, object: {name: Book}}, must_not: exist}`

> No consumption link whose object is "Book" is allowed.

<details><summary>Models</summary>

```
== 0 reports
Lending affects Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: link, link: agent, process: {kind: process, name: Returning}}, must_not: exist}`

> No agent link whose process is "Returning" is allowed.

<details><summary>Models</summary>

```
== 0 reports
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Librarian handles Returning.
Returning consumes Loan Record.
Returning yields Receipt.
```

</details>

`{for: {kind: process, name: Old Lending}, must_not: exist}`

> No process named "Old Lending" is allowed.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Old Lending consumes Book.
Old Lending yields Loan Record.
```

</details>

`{for: {kind: link, link: aggregation}, must_not: exist}`

> No aggregation link is allowed.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Library consists of Shelf.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: link, link: change}, must_not: exist}`

> No change link is allowed.

<details><summary>Models</summary>

```
== 0 reports
Lending affects Book.
Lending yields Loan Record.
== 1 report
Book can be available or lent.
Lending changes Book from available to lent.
Lending yields Loan Record.
```

</details>

## property

`{for: {kind: process}, must: {essence: physical}}`

> Every process is physical.

<details><summary>Models</summary>

```
== 0 reports
Lending is physical.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: object, name: Book}, must: {affiliation: environmental}}`

> Every object named "Book" is environmental.

<details><summary>Models</summary>

```
== 0 reports
Book is environmental.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing}, must: {essence: informatical, affiliation: systemic}}`

> Every thing is informatical and systemic.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Book is environmental.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: object, name: Librarian}, must: {human: true}}`

> Every object named "Librarian" is a human.

<details><summary>Models</summary>

```
== 0 reports | humans=Librarian
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
// (an agent that is not a human is an error of the norm, OPM-9-028: here Librarian is an instrument)
== 1 report | humans=Clerk
Lending consumes Book.
Lending requires Librarian.
Lending yields Loan Record.
```

</details>

## name

`{for: {kind: process}, must: {name_matches: "[A-Z][a-z]+ing"}}`

> The name of every process matches "[A-Z][a-z]+ing" (the whole name).

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Book Lending consumes Book.
Book Lending yields Loan Record.
```

</details>

`{for: {kind: object}, must: {name_words_max: 1}}`

> The name of every object has at most one word.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Receipt.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: process}, must: {name_starts_with: [Book, Card]}}`

*a whole first word, not the start of a word*

> The name of every process starts with one of the words "Book", "Card".

<details><summary>Models</summary>

```
== 0 reports
Book Lending consumes Book.
Book Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Booking consumes Book.
Booking yields Loan Record.
```

</details>

## has, has_not (when, then)

`{for: {kind: process, has: {link: consumption, with: {name: Request}}}, must: {link: result, min: 1}}`

> Every process that consumes an object named "Request" yields at least one object (result link).

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Request.
Lending yields Loan Record.
// a process that does not consume Request is not concerned
== 0 reports
Lending consumes Book.
Lending affects Catalog System.
== 1 report
Lending consumes Request.
Lending affects Catalog System.
```

</details>

`{for: {kind: process, has: {link: consumption, min: 2}}, must: {link: result, min: 1}}`

> Every process that consumes at least 2 objects yields at least one object (result link).

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending affects Catalog System.
== 0 reports
Lending consumes Book.
Lending consumes Card.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending consumes Card.
Lending affects Catalog System.
```

</details>

`{for: {kind: process, has_not: {link: agent}}, must: {link: instrument, min: 1}}`

> Every process that is handled by no object requires at least one object (instrument link).

<details><summary>Models</summary>

```
== 0 reports
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
== 0 reports
Lending consumes Book.
Lending requires Catalog System.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: object, has: {link: consumption}}, must: {essence: physical}}`

> Every object that is consumed by a process is physical.

<details><summary>Models</summary>

```
== 0 reports
Book is physical.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

## is_a, instance_of (structural things have no kind: kind thing)

`{for: {kind: thing, is_a: Car}, must: {essence: physical}}`

> Every thing that is "Car" or a specialization of it is physical.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 2 reports
Sports Car is a Car.
Lending consumes Book.
Lending yields Loan Record.
// over two levels
== 3 reports
Racing Car is a Sports Car.
Sports Car is a Car.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, instance_of: Order}, must: {affiliation: environmental}}`

> Every thing that is an instance of "Order" is environmental.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Order 17 is an instance of Order.
Lending consumes Book.
Lending yields Loan Record.
// an instance of a specialization of Order is an instance of Order
== 1 report
Rush Order is an Order.
Order 18 is an instance of Rush Order.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

## part_of, feature_of (with inheritance, not a part of a part)

`{for: {kind: thing, part_of: Car}, must: {essence: physical}}`

> Every thing that is a part of "Car" is physical.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Car consists of Engine.
Lending consumes Book.
Lending yields Loan Record.
// Spoiler is a part of Sports Car, a Car; Piston is a part of a part
== 2 reports
Car consists of Engine.
Engine consists of Piston.
Sports Car is a Car.
Sports Car consists of Spoiler.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, part_of: Sports Car}, must: {essence: physical}}`

*Sports Car inherits the parts of Car*

> Every thing that is a part of "Sports Car" is physical.

<details><summary>Models</summary>

```
== 0 reports
Car consists of Engine.
Lending consumes Book.
Lending yields Loan Record.
== 2 reports
Car consists of Engine.
Sports Car is a Car.
Sports Car consists of Spoiler.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, feature_of: Order}, must_not: exist}`

> No thing that is a feature of "Order" is allowed.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Order exhibits Owner.
Lending consumes Book.
Lending yields Loan Record.
== 2 reports
Order exhibits Owner.
Rush Order is an Order.
Rush Order exhibits Priority.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

## in (OPDs)

`{for: {kind: process, in: SD}, must: {link: agent, min: 1}}`

*Lending is shown in SD and handled by Librarian; Checking and Recording are shown only in SD1*

> Every process shown in SD is handled by at least one object (agent link).

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record.
== 1 report
OPL specification of Lending
SD: Lending
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: process, in: leaf}, must: {link: agent, min: 1}}`

*a leaf OPD has no refinement: SD1 here (Recording has no agent), SD alone below*

> Every process shown in a leaf OPD is handled by at least one object (agent link).

<details><summary>Models</summary>

```
== 1 report
OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record.
== 0 reports
OPL specification of Lending
SD: Lending
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: link, link: instrument, in: SD1}, must_not: exist}`

> No instrument link in SD1 is allowed.

<details><summary>Models</summary>

```
== 2 reports
OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record.
== 0 reports
OPL specification of Lending
SD: Lending
Lending consumes Book.
Lending requires Catalog System.
Lending yields Loan Record.
```

</details>

## links: state, modifier

`{for: {kind: link, link: consumption, object: {name: Book}, state: lent}, must_not: exist}`

> No consumption link whose object is "Book" at state "lent" is allowed.

<details><summary>Models</summary>

```
== 0 reports
Book can be available or lent.
Lending consumes available Book.
Lending yields Loan Record.
== 1 report
Book can be available or lent.
Returning consumes lent Book.
Returning yields Receipt.
```

</details>

`{for: {kind: link, link: change, state: lent}, must_not: exist}`

*the state of a change link: its from state or its to state*

> No change link at state "lent" is allowed.

<details><summary>Models</summary>

```
== 0 reports
Book can be new, available, or lent.
Shelving changes Book from new to available.
Shelving yields Shelf Mark.
== 1 report
Book can be available or lent.
Lending changes Book from available to lent.
Lending yields Loan Record.
== 1 report
Book can be available or lent.
Returning changes Book from lent to available.
Returning yields Receipt.
```

</details>

`{for: {kind: link, link: consumption, modifier: event}, must_not: exist}`

> No consumption link with the event modifier is allowed.

<details><summary>Models</summary>

```
== 0 reports
Printing consumes Paper.
Printing yields Page.
== 1 report
Paper initiates Printing, which consumes Paper.
Printing yields Page.
```

</details>

`{for: {kind: link, link: consumption, modifier: none}, must_not: exist}`

> No consumption link without a modifier is allowed.

<details><summary>Models</summary>

```
== 0 reports
Paper initiates Printing, which consumes Paper.
Printing yields Page.
== 1 report
Printing consumes Paper.
Printing yields Page.
```

</details>

`{for: {kind: link, modifier: condition}, must_not: exist}`

> No link with the condition modifier is allowed.

<details><summary>Models</summary>

```
== 0 reports
Printing consumes Paper.
Printing yields Page.
== 1 report
Printing occurs if Paper exists, in which case Paper is consumed, otherwise Printing is skipped.
Printing yields Page.
```

</details>

## the same selectors in exists (SPARQL)

`{for: {kind: model}, must: {exists: {kind: object, has: {link: agent}}, min: 2}}`

> The model contains at least 2 objects that handle a process.

<details><summary>Models</summary>

```
== 0 reports
Clerk handles Lending.
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: process, has: {link: consumption, min: 2}}}}`

> The model contains at least one process that consumes at least 2 objects.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending consumes Card.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: process, has_not: {link: agent}}, max: 0}}`

> The model contains no process that is handled by no object.

<details><summary>Models</summary>

```
== 0 reports
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: thing, is_a: Order}, min: 2}}`

> The model contains at least 2 things that are "Order" or specializations of it.

<details><summary>Models</summary>

```
== 0 reports
Rush Order is an Order.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Order 17 is an instance of Order.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: thing, instance_of: Order}}}`

> The model contains at least one thing that is an instance of "Order".

<details><summary>Models</summary>

```
== 0 reports
Rush Order is an Order.
Order 18 is an instance of Rush Order.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Rush Order is an Order.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: thing, part_of: Car}}}`

> The model contains at least one thing that is a part of "Car".

<details><summary>Models</summary>

```
== 0 reports
Sports Car is a Car.
Sports Car consists of Spoiler.
Lending consumes Book.
Lending yields Loan Record.
// a part of the general of Car is a part of Car (inherited)
== 0 reports
Vehicle consists of Wheel.
Car is a Vehicle.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: thing, part_of: Sports Car}}}`

> The model contains at least one thing that is a part of "Sports Car".

<details><summary>Models</summary>

```
== 0 reports
Car consists of Engine.
Sports Car is a Car.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Car consists of Engine.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: thing, feature_of: Order}}}`

> The model contains at least one thing that is a feature of "Order".

<details><summary>Models</summary>

```
== 0 reports
Rush Order is an Order.
Rush Order exhibits Priority.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: process, in: leaf}, min: 3}}`

> The model contains at least 3 processes shown in a leaf OPD.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record.
== 1 report
OPL specification of Lending
SD: Lending
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: process, in: SD1}}}`

> The model contains at least one process shown in SD1.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record.
== 1 report
OPL specification of Lending
SD: Lending
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

## states

`{for: {kind: object, name: Document}, must: {states: [draft, approved]}}`

> Every object named "Document" has the states "draft" and "approved".

<details><summary>Models</summary>

```
== 0 reports
Document can be draft, approved, or archived.
Approving changes Document from draft to approved.
Approving yields Stamp.
== 1 report
Document can be draft or archived.
Archiving changes Document from draft to archived.
Archiving yields Stamp.
// each missing state is reported
== 2 reports
Document can be new or archived.
Archiving changes Document from new to archived.
Archiving yields Stamp.
```

</details>

`{for: {kind: object, name: Document}, must: {states_only: [draft, approved]}}`

> Every object named "Document" has no states other than "draft" or "approved".

<details><summary>Models</summary>

```
== 0 reports
Document can be draft or approved.
Approving changes Document from draft to approved.
Approving yields Stamp.
== 1 report
Document can be draft, approved, or archived.
Approving changes Document from draft to approved.
Approving yields Stamp.
```

</details>

`{for: {kind: object, has: {states_min: 1}}, must: {states_min: 2, states_max: 3}}`

> Every object that has at least one state has between 2 and 3 states.

<details><summary>Models</summary>

```
== 0 reports
Document can be draft or approved.
Approving changes Document from draft to approved.
Approving yields Stamp.
== 1 report
Document can be draft, approved, archived, or deleted.
Approving changes Document from draft to approved.
Approving yields Stamp.
```

</details>

`{for: {kind: object, has: {states_min: 1}}, must: {state_marked: initial}}`

> Every object that has at least one state has an initial state.

<details><summary>Models</summary>

```
== 0 reports
Document can be draft or approved.
State draft of Document is initial.
Approving changes Document from draft to approved.
Approving yields Stamp.
== 1 report
Document can be draft or approved.
Approving changes Document from draft to approved.
Approving yields Stamp.
// an object without states is not concerned
== 0 reports
Approving consumes Document.
Approving yields Stamp.
```

</details>

`{for: {kind: thing, feature_of: Electric Kettle}, must: {states: ["3"]}}`

*an attribute has the values of the attribute of the same name of a general*

> Every thing that is a feature of "Electric Kettle" has the state "3".

<details><summary>Models</summary>

```
== 0 reports
Kettle exhibits Capacity.
Capacity of Kettle can be 1, 2, or 3.
Electric Kettle is a Kettle.
Electric Kettle exhibits Capacity.
Heating affects Electric Kettle.
Heating yields Steam.
// Capacity of Kettle is a feature of Electric Kettle too (inherited, see feature_of): both miss "3"
== 2 reports
Kettle exhibits Capacity.
Capacity of Kettle can be 1 or 2.
Electric Kettle is a Kettle.
Electric Kettle exhibits Capacity.
Heating affects Electric Kettle.
Heating yields Steam.
```

</details>

`{for: {kind: object, name: Contract}, must: {states: [draft]}}`

*the states of an object are not inherited by its specialization (as OPM-9-036 of the norm)*

> Every object named "Contract" has the state "draft".

<details><summary>Models</summary>

```
== 1 report
Document can be draft or approved.
Contract is a Document.
Approving changes Document from draft to approved.
Approving yields Stamp.
Signing consumes Contract.
Signing yields Copy.
== 0 reports
Contract can be draft or signed.
Signing changes Contract from draft to signed.
Signing yields Copy.
```

</details>

`{for: {kind: object, has: {states: [lent]}}, must: {link: effect, min: 1}}`

*a state condition in a rule of SHACL Core (the condition is a SPARQL constraint of the node)*

> Every object that has the state "lent" is affected by at least one process (effect link).

<details><summary>Models</summary>

```
== 0 reports
Book can be available or lent.
Lending changes Book from available to lent.
Lending yields Loan Record.
== 1 report
Book can be available or lent.
Reading requires Book.
Reading yields Note.
```

</details>

`{for: {kind: object, name: Book, has_not: {states_min: 1}}, must: {essence: physical}}`

> Every object named "Book" that has no state is physical.

<details><summary>Models</summary>

```
== 0 reports
Book can be available or lent.
Lending changes Book from available to lent.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

## a state as the focus

`{for: {kind: state}, must: {name_matches: "[a-z ]+"}}`

> The name of every state matches "[a-z ]+" (the whole name).

<details><summary>Models</summary>

```
== 0 reports
Document can be draft or approved.
Approving changes Document from draft to approved.
Approving yields Stamp.
== 3 reports
Kettle exhibits Capacity.
Capacity of Kettle can be 1, 2, or 3.
Heating affects Kettle.
Heating yields Steam.
```

</details>

`{for: {kind: state, name: archived, of: {name: Document}}, must_not: exist}`

> No state named "archived" of "Document" is allowed.

<details><summary>Models</summary>

```
== 0 reports
Document can be draft or approved.
Approving changes Document from draft to approved.
Approving yields Stamp.
== 1 report
Document can be draft, approved, or archived.
Approving changes Document from draft to approved.
Approving yields Stamp.
// another object may have it
== 0 reports
Folder can be open or archived.
Archiving changes Folder from open to archived.
Archiving yields Label.
```

</details>

`{for: {kind: state, final: true, name: open}, must_not: exist}`

> No final state named "open" is allowed.

<details><summary>Models</summary>

```
== 0 reports
Folder can be open or archived.
State archived of Folder is final.
Archiving changes Folder from open to archived.
Archiving yields Label.
== 1 report
Folder can be open or archived.
State open of Folder is final.
Archiving changes Folder from archived to open.
Archiving yields Label.
```

</details>

`{for: {kind: model}, must: {exists: {kind: state, final: true}}}`

> The model contains at least one final state.

<details><summary>Models</summary>

```
== 0 reports
Folder can be open or archived.
State archived of Folder is final.
Archiving changes Folder from open to archived.
Archiving yields Label.
== 1 report
Folder can be open or archived.
Archiving changes Folder from open to archived.
Archiving yields Label.
```

</details>

`{for: {kind: model}, must: {exists: {kind: state, initial: false, of: {name: Folder}}, max: 1}}`

> The model contains at most one non-initial state of "Folder".

<details><summary>Models</summary>

```
== 0 reports
Folder can be open or archived.
State open of Folder is initial.
Archiving changes Folder from open to archived.
Archiving yields Label.
== 1 report
Folder can be open, closed, or archived.
State open of Folder is initial.
Archiving changes Folder from open to archived.
Archiving yields Label.
```

</details>

## transitions: a state entered / left by processes

`{for: {kind: state, initial: false}, must: {entered: true}}`

*entered: a change to it, a result in it, or a result without a state into the initial state*

> Every non-initial state is entered by at least one process (a change to it, or a result in it; a result without a state enters the initial state).

<details><summary>Models</summary>

```
== 0 reports
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping changes Order from approved to shipped.
// "from any other state to s" enters s
== 0 reports
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping changes Order from any other state to shipped.
== 1 report
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
```

</details>

`{for: {kind: state}, must: {entered: true}}`

> Every state is entered by at least one process (a change to it, or a result in it; a result without a state enters the initial state).

<details><summary>Models</summary>

```
== 0 reports
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping changes Order from approved to shipped.
// without the initial mark the result without a state enters no state
== 1 report
Order can be draft, approved, or shipped.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping changes Order from approved to shipped.
```

</details>

`{for: {kind: state, final: false}, must: {left: true}}`

*left: a change from it, a consumption in it, or a consumption without a state (from any state)*

> Every non-final state is left by at least one process (a change from it, or a consumption in it or without a state).

<details><summary>Models</summary>

```
== 1 report
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping changes Order from approved to shipped.
== 0 reports
Order can be draft, approved, or shipped.
State draft of Order is initial.
State shipped of Order is final.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping changes Order from approved to shipped.
== 0 reports
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping changes Order from approved to shipped.
Archiving consumes Order.
Archiving yields Archive Entry.
```

</details>

`{for: {kind: state, name: approved}, must: {entered: {name: Approving}}}`

> Every state named "approved" is entered by a process named "Approving" (a change to it, or a result in it; a result without a state enters the initial state).

<details><summary>Models</summary>

```
== 0 reports
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping changes Order from approved to shipped.
== 1 report
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Checking changes Order from draft to approved.
Shipping changes Order from approved to shipped.
```

</details>

`{for: {kind: state, name: shipped, of: {name: Order}}, must: {entered_only: {name: Shipping}}}`

> Every state named "shipped" of "Order" is entered only by processes named "Shipping" (a change to it, or a result in it; a result without a state enters the initial state).

<details><summary>Models</summary>

```
== 0 reports
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping changes Order from approved to shipped.
== 1 report
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping changes Order from approved to shipped.
Returning changes Order from shipped to approved.
Forcing changes Order from draft to shipped.
```

</details>

`{for: {kind: state, name: approved}, must: {left_only: {name: Shipping}}}`

> Every state named "approved" is left only by processes named "Shipping" (a change from it, or a consumption in it or without a state).

<details><summary>Models</summary>

```
== 0 reports
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping consumes approved Order.
Shipping yields Parcel.
== 1 report
Order can be draft, approved, or shipped.
State draft of Order is initial.
Creating consumes Request.
Creating yields Order.
Approving changes Order from draft to approved.
Shipping changes Order from approved to shipped.
Cancelling changes Order from approved to draft.
```

</details>

## inheritance of procedural links (ISO 10.3.4.2)

`{for: {kind: process}, must: {link: agent, min: 1}}`

*Rush Lending is a Lending: it has the agent of Lending*

> Every process is handled by at least one object (agent link).

<details><summary>Models</summary>

```
== 0 reports
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
Rush Lending is a Lending.
Rush Lending consumes Fee.
Rush Lending yields Receipt.
== 1 report
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
Returning consumes Loan Record.
Returning yields Receipt.
```

</details>

`{for: {kind: process, name: Lending}, must: {link: consumption, with: {name: Fee}}}`

*a general does not get the links of its specialization*

> Every process named "Lending" consumes at least one object named "Fee" (consumption link).

<details><summary>Models</summary>

```
== 1 report
Lending consumes Book.
Lending yields Loan Record.
Rush Lending is a Lending.
Rush Lending consumes Fee.
Rush Lending yields Receipt.
== 0 reports
Lending consumes Fee.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: process, has: {link: agent}}, min: 2}}`

> The model contains at least 2 processes that are handled by an object.

<details><summary>Models</summary>

```
== 0 reports
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
Rush Lending is a Lending.
Rush Lending consumes Fee.
Rush Lending yields Receipt.
== 1 report
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
Returning consumes Loan Record.
Returning yields Receipt.
```

</details>

## structure (things only in structural sentences have no kind: kind thing)

`{for: {kind: thing, name: Order}, must: {exhibits: [Owner, Total]}}`

> Every thing named "Order" exhibits "Owner" and "Total".

<details><summary>Models</summary>

```
== 0 reports
Order exhibits Owner and Total.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Order exhibits Owner.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, name: Rush Order}, must: {exhibits: [Owner]}}`

*a feature inherited from a general or a class counts*

> Every thing named "Rush Order" exhibits "Owner".

<details><summary>Models</summary>

```
== 0 reports
Order exhibits Owner.
Rush Order is an Order.
Lending consumes Book.
Lending yields Loan Record.
== 0 reports
Order exhibits Owner.
Rush Order is an instance of Order.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Rush Order exhibits Priority.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, name: Order}, must: {attributes: [Total], operations: [Pricing]}}`

*"as well as" lists the operations*

> Every thing named "Order" exhibits the attribute "Total" and exhibits the operation "Pricing".

<details><summary>Models</summary>

```
== 0 reports
Order exhibits Total, as well as Pricing.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Order exhibits Total and Pricing.
Lending consumes Book.
Lending yields Loan Record.
== 2 reports
Order exhibits Pricing, as well as Total.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, is_a: Order}, must: {exhibits_only: [Owner, Total]}}`

> Every thing that is "Order" or a specialization of it exhibits no features other than "Owner" or "Total".

<details><summary>Models</summary>

```
== 0 reports
Order exhibits Owner and Total.
Rush Order is an Order.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Order exhibits Owner and Total.
Rush Order is an Order.
Rush Order exhibits Priority.
Lending consumes Book.
Lending yields Loan Record.
// a feature of Order is reported at Order and at Rush Order, which inherits it
== 2 reports
Order exhibits Owner and Discount.
Rush Order is an Order.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, name: Car}, must: {consists_of: {name: Engine}}}`

> Every thing named "Car" consists of at least one thing named "Engine".

<details><summary>Models</summary>

```
== 0 reports
Car consists of Engine and Wheels.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Car consists of Wheels.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, is_a: Car}, must: {consists_of: {kind: thing}, min: 3}}`

*"4 Wheels" is one part; Sports Car inherits the parts of Car*

> Every thing that is "Car" or a specialization of it consists of at least 3 things.

<details><summary>Models</summary>

```
== 1 report
Car consists of 4 Wheels and Engine.
Sports Car is a Car.
Sports Car consists of Spoiler.
Lending consumes Book.
Lending yields Loan Record.
== 0 reports
Car consists of Wheels, Engine, and Seat.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, name: Car}, must: {consists_of: {kind: thing}, max: 2}}`

> Every thing named "Car" consists of at most 2 things.

<details><summary>Models</summary>

```
== 0 reports
Car consists of Wheels and Engine.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Car consists of Wheels, Engine, and Seat.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, name: Car}, must: {consists_only: [Engine, Wheels]}}`

> Every thing named "Car" consists of no parts other than "Engine" or "Wheels".

<details><summary>Models</summary>

```
== 0 reports
Car consists of 4 Wheels and Engine.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Car consists of Engine and Seat.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, name: Rush Order}, must: {is_a: Order}}`

> Every thing named "Rush Order" is "Order" or a specialization of it.

<details><summary>Models</summary>

```
== 0 reports
Rush Order is an Order.
Lending consumes Book.
Lending yields Loan Record.
// over two levels
== 0 reports
Express Order is an Order.
Rush Order is an Express Order.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Rush Order exhibits Priority.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, name: Order 17}, must: {instance_of: Order}}`

> Every thing named "Order 17" is an instance of "Order".

<details><summary>Models</summary>

```
== 0 reports
Order 17 is an instance of Order.
Lending consumes Book.
Lending yields Loan Record.
== 0 reports
Rush Order is an Order.
Order 17 is an instance of Rush Order.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Order 17 exhibits Total.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

## structure conditions

`{for: {kind: thing, has: {consists_of: {name: Engine}}}, must: {essence: physical}}`

> Every thing that consists of a thing named "Engine" is physical.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 2 reports
Car consists of Engine.
Sports Car is a Car.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, has: {attributes: [Owner]}}, must: {name_words_max: 1}}`

> The name of every thing that has the attribute "Owner" has at most one word.

<details><summary>Models</summary>

```
== 0 reports
Order exhibits Owner.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Order exhibits Owner.
Rush Order is an Order.
Lending consumes Book.
Lending yields Loan Record.
// an operation named Owner is not an attribute
== 0 reports
Rush Order exhibits Total, as well as Owner.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: thing, is_a: Car, has_not: {consists_of: {name: Engine}}}, must_not: exist}`

> No thing that is "Car" or a specialization of it that consists of no thing named "Engine" is allowed.

<details><summary>Models</summary>

```
== 0 reports
Car consists of Engine.
Sports Car is a Car.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Car consists of Wheels.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: thing, has: {attributes: [Owner]}}, min: 2}}`

> The model contains at least 2 things that have the attribute "Owner".

<details><summary>Models</summary>

```
== 0 reports
Order exhibits Owner.
Rush Order is an Order.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Order exhibits Owner.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: thing, has: {consists_of: {kind: thing}, min: 2}}}}`

> The model contains at least one thing that consists of at least 2 things.

<details><summary>Models</summary>

```
== 0 reports
Car consists of Wheels and Engine.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Car consists of Engine.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: thing, has: {operations: [Pricing]}}}}`

> The model contains at least one thing that has the operation "Pricing".

<details><summary>Models</summary>

```
== 0 reports
Order exhibits Total, as well as Pricing.
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Order exhibits Total and Pricing.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

## order of subprocesses (strictly: parallel ones break before / after / first / last)

`{for: {kind: process, name: Checking}, must: {before: {name: Recording}}}`

> Every process named "Checking" comes before every process named "Recording" of the same in-zoom.

<details><summary>Models</summary>

```
== 0 reports
Lending zooms into Checking and Recording, in that sequence.
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
== 1 report
Lending zooms into Recording and Checking, in that sequence.
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
== 1 report
Lending zooms into parallel Checking and Recording.
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
// silent outside a common in-zoom
== 0 reports
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
```

</details>

`{for: {kind: process, name: Recording}, must: {after: {name: Checking}}}`

> Every process named "Recording" comes after every process named "Checking" of the same in-zoom.

<details><summary>Models</summary>

```
== 0 reports
Lending zooms into Checking and Recording, in that sequence.
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
== 1 report
Lending zooms into Recording and Checking, in that sequence.
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
```

</details>

`{for: {kind: process, name: Checking}, must: {first: true}}`

> Every process named "Checking" is the first subprocess of its in-zoom.

<details><summary>Models</summary>

```
== 0 reports
Lending zooms into Checking, Recording, and Archiving, in that sequence.
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
Archiving consumes Folder.
Archiving yields Archive Entry.
== 1 report
Lending zooms into Recording, Checking, and Archiving, in that sequence.
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
Archiving consumes Folder.
Archiving yields Archive Entry.
== 1 report
Lending zooms into parallel Checking and Recording.
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
```

</details>

`{for: {kind: process, name: Recording}, must: {last: true}}`

*each subprocess after it or in parallel is reported*

> Every process named "Recording" is the last subprocess of its in-zoom.

<details><summary>Models</summary>

```
== 0 reports
Lending zooms into Checking and Recording, in that sequence.
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
== 2 reports
Lending zooms into Checking, parallel Recording and Archiving, and Closing, in that sequence.
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
Archiving consumes Folder.
Archiving yields Archive Entry.
Closing consumes Ticket.
Closing yields Receipt.
```

</details>

## flow of objects in an in-zoom (a use before a later or parallel yield; an effect is left to the norm)

`{for: {kind: process}, must: {no_use_before_yield: true}}`

> Every process consumes, requires or is handled by no object that a later or parallel subprocess of its in-zoom yields.

<details><summary>Models</summary>

```
== 0 reports
Assembling zooms into Mixing and Painting, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
== 1 report
Assembling zooms into Painting and Mixing, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
== 1 report
Assembling zooms into Painting and Mixing, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting requires Primer.
Painting consumes Part.
Painting yields Painted Part.
== 1 report
Assembling zooms into Painting and Hiring, in that sequence.
Hiring consumes Budget.
Hiring yields Painter.
Painter handles Painting.
Painting consumes Part.
Painting yields Painted Part.
// a parallel subprocess counts as later
== 1 report
Assembling zooms into parallel Painting and Mixing.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
// one report for each used object
== 2 reports
Assembling zooms into Painting, Mixing, and Cutting, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Cutting consumes Sheet.
Cutting yields Part.
Painting consumes Primer.
Painting requires Part.
Painting yields Painted Part.
// a link with the condition modifier is not a use (the process is skipped without the object)
== 0 reports
Assembling zooms into Painting and Mixing, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting occurs if Primer exists, in which case Primer is consumed, otherwise Painting is skipped.
Painting consumes Part.
Painting yields Painted Part.
// silent outside an in-zoom (not checked: an I entry)
== 0 reports
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
```

</details>

`{for: {kind: process, subprocess_of: Assembling}, must: {no_use_before_yield: consumption}}`

> Every process that is a subprocess of "Assembling" consumes no object that a later or parallel subprocess of its in-zoom yields.

<details><summary>Models</summary>

```
== 0 reports
Assembling zooms into Painting and Mixing, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting requires Primer.
Painting consumes Part.
Painting yields Painted Part.
== 1 report
Assembling zooms into Painting and Mixing, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
// only the in-zoom of Assembling
== 0 reports
Finishing zooms into Painting and Mixing, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
```

</details>

## OPDs (need OPD paragraphs; without them not checked)

`{for: {kind: opd, name: SD}, must: {shows: {kind: thing}, max: 3}}`

> Every OPD named "SD" shows at most 3 things.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Lending
SD: Lending
Lending consumes Book.
Lending yields Loan Record.
== 1 report
OPL specification of Lending
SD: Lending
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
== 0 reports
Librarian handles Lending.
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: opd, name: SD}, must: {shows: {kind: process}, min: 1, max: 1}}`

> Every OPD named "SD" shows exactly one process.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Lending
SD: Lending
Lending consumes Book.
Lending yields Loan Record.
== 1 report
OPL specification of Lending
SD: Lending
Lending consumes Book.
Lending yields Loan Record.
Returning is environmental.
Returning consumes Loan Record.
Returning yields Receipt.
```

</details>

`{for: {kind: opd, leaf: true}, must: {shows: {kind: process}, min: 2}}`

> Every leaf OPD shows at least 2 processes.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record.
== 1 report
OPL specification of Lending
SD: Lending
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: process, in: SD, affiliation: systemic}, must: {refined: in-zoomed}}`

> Every systemic process shown in SD is in-zoomed.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record.
== 1 report
OPL specification of Lending
SD: Lending
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: process, name: Lending}, must: {refined: any}}`

*refined does not need OPD paragraphs: a "zooms into" sentence is enough*

> Every process named "Lending" is refined (in-zoomed or unfolded).

<details><summary>Models</summary>

```
== 0 reports
Lending zooms into Checking and Recording, in that sequence.
Checking consumes Request.
Checking yields Approval.
Recording consumes Form.
Recording yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: model}, must: {exists: {kind: opd}, max: 1}}`

> The model contains at most one OPD.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Lending
SD: Lending
Lending consumes Book.
Lending yields Loan Record.
== 1 report
OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record.
```

</details>

`{for: {kind: opd, name: SD1}, must_not: exist}`

> No OPD named "SD1" is allowed.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Lending
SD: Lending
Lending consumes Book.
Lending yields Loan Record.
== 1 report
OPL specification of Book Lending
SD: Book Lending
Book can be available or lent.
Librarian handles Lending.
Lending requires Catalog System.
Lending changes Book from available to lent.
Lending yields Loan Record.
SD1: Lending in-zoomed
SD is refined by in-zooming Lending in SD1.
Lending zooms into Checking and Recording, in that sequence.
Librarian handles Checking.
Checking requires Catalog System.
Checking changes Book from available to lent.
Recording requires Catalog System.
Recording yields Loan Record.
```

</details>

`{for: {kind: opd, refinement: in-zooming}, must: {shows: {kind: thing, name: Banana}, min: 1}}`

*an OPD made by refining a thing (refinement): the OPD of a "zooms into" sentence or the child of "SD is refined by"*

> Every OPD that in-zooms a thing shows at least one thing named "Banana".

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Snack
SD: Snack
Person handles Eating.
Eating consumes Food.
Eating yields Energy.
SD1: Eating in-zoomed
SD is refined by in-zooming Eating in SD1.
Eating zooms into Peeling and Chewing, in that sequence.
Person handles Peeling.
Person handles Chewing.
Peeling consumes Food.
Peeling yields Banana.
Chewing consumes Banana.
Chewing yields Energy.
== 1 report
OPL specification of Snack
SD: Snack
Person handles Eating.
Eating consumes Food.
Eating yields Energy.
SD1: Eating in-zoomed
SD is refined by in-zooming Eating in SD1.
Eating zooms into Peeling and Chewing, in that sequence.
Person handles Peeling.
Person handles Chewing.
Peeling consumes Food.
Peeling yields Pulp.
Chewing consumes Pulp.
Chewing yields Energy.
// a thing known only from a structural sentence counts (kind thing)
== 0 reports
OPL specification of Snack
SD: Snack
Person handles Eating.
Eating consumes Food.
Eating yields Energy.
SD1: Eating in-zoomed
SD is refined by in-zooming Eating in SD1.
Eating zooms into Peeling and Chewing, in that sequence.
Person handles Peeling.
Person handles Chewing.
Peeling consumes Food.
Peeling yields Pulp.
Chewing consumes Pulp.
Chewing yields Energy.
Fruit Bowl consists of Banana.
```

</details>

`{for: {kind: model}, must: {exists: {kind: opd, refinement: in-zooming}}}`

> The model contains at least one OPD that in-zooms a thing.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Snack
SD: Snack
Person handles Eating.
Eating consumes Food.
Eating yields Energy.
SD1: Eating in-zoomed
SD is refined by in-zooming Eating in SD1.
Eating zooms into Peeling and Chewing, in that sequence.
Person handles Peeling.
Person handles Chewing.
Peeling consumes Food.
Peeling yields Pulp.
Chewing consumes Pulp.
Chewing yields Energy.
== 1 report
OPL specification of Snack
SD: Snack
Person handles Eating.
Eating consumes Food.
Eating yields Energy.
```

</details>

`{for: {kind: opd, refinement: any}, must_not: exist}`

> No OPD that in-zooms or unfolds a thing is allowed.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Snack
SD: Snack
Person handles Eating.
Eating consumes Food.
Eating yields Energy.
== 1 report
OPL specification of Snack
SD: Snack
Person handles Eating.
Eating consumes Food.
Eating yields Energy.
SD1: Eating in-zoomed
SD is refined by in-zooming Eating in SD1.
Eating zooms into Peeling and Chewing, in that sequence.
Person handles Peeling.
Person handles Chewing.
Peeling consumes Food.
Peeling yields Pulp.
Chewing consumes Pulp.
Chewing yields Energy.
```

</details>

## subprocess_of (the subprocesses of an in-zoom; not parts)

`{for: {kind: process, subprocess_of: Admitting}, must: {link: agent, min: 1}}`

> Every process that is a subprocess of "Admitting" is handled by at least one object (agent link).

<details><summary>Models</summary>

```
// Billing is no subprocess of Admitting: it needs no agent
== 0 reports
Admitting zooms into Registering and Examining, in that sequence.
Nurse handles Registering.
Doctor handles Examining.
Registering consumes Referral.
Registering yields Patient File.
Examining consumes Patient File.
Examining yields Diagnosis.
Billing consumes Diagnosis.
Billing yields Invoice.
== 1 report
Admitting zooms into Registering and Examining, in that sequence.
Nurse handles Registering.
Registering consumes Referral.
Registering yields Patient File.
Examining consumes Patient File.
Examining yields Diagnosis.
Billing consumes Diagnosis.
Billing yields Invoice.
```

</details>

`{for: {kind: model}, must: {exists: {kind: process, subprocess_of: Admitting}, min: 3}}`

> The model contains at least 3 processes that are subprocesses of "Admitting".

<details><summary>Models</summary>

```
== 0 reports
Admitting zooms into Registering, Examining, and Discharging, in that sequence.
Registering consumes Referral.
Registering yields Patient File.
Examining consumes Patient File.
Examining yields Diagnosis.
Discharging consumes Diagnosis.
Discharging yields Discharge Letter.
== 1 report
Admitting zooms into Registering and Examining, in that sequence.
Registering consumes Referral.
Registering yields Patient File.
Examining consumes Patient File.
Examining yields Diagnosis.
```

</details>

`{for: {kind: process, name: Registering, subprocess_of: Admitting}, must: {first: true}}`

> Every process named "Registering" that is a subprocess of "Admitting" is the first subprocess of its in-zoom.

<details><summary>Models</summary>

```
== 0 reports
Admitting zooms into Registering, Examining, and Discharging, in that sequence.
Registering consumes Referral.
Registering yields Patient File.
Examining consumes Patient File.
Examining yields Diagnosis.
Discharging consumes Diagnosis.
Discharging yields Discharge Letter.
== 1 report
Admitting zooms into Examining, Registering, and Discharging, in that sequence.
Registering consumes Referral.
Registering yields Patient File.
Examining consumes Patient File.
Examining yields Diagnosis.
Discharging consumes Diagnosis.
Discharging yields Discharge Letter.
```

</details>

## position (first, last) and parallel subprocesses of an in-zoom

`{for: {kind: process, position: first}, must: {link: agent, min: 1}}`

*all parallel subprocesses of the first step are first; without an in-zoom not checked*

> Every process that is the first subprocess of its in-zoom is handled by at least one object (agent link).

<details><summary>Models</summary>

```
== 0 reports
Assembling zooms into Mixing, Painting, and Drying, in that sequence.
Mixer handles Mixing.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
Drying consumes Painted Part.
Drying yields Dry Part.
== 1 report
Assembling zooms into Mixing, Painting, and Drying, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
Drying consumes Painted Part.
Drying yields Dry Part.
== 1 report
Assembling zooms into parallel Mixing and Cutting, Painting, and Drying, in that sequence.
Mixer handles Mixing.
Mixing consumes Pigment.
Mixing yields Primer.
Cutting consumes Sheet.
Cutting yields Part.
Painting consumes Primer.
Painting yields Painted Part.
Drying consumes Painted Part.
Drying yields Dry Part.
== 0 reports
Mixing consumes Pigment.
Mixing yields Primer.
```

</details>

`{for: {kind: object, name: Primer}, must: {link: consumption, only: {position: last}}}`

> Every object named "Primer" is consumed only by processes that are the last subprocesses of their in-zooms (consumption link).

<details><summary>Models</summary>

```
== 0 reports
Assembling zooms into Mixing and Painting, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
== 1 report
Assembling zooms into Mixing, Painting, and Drying, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
Drying consumes Painted Part.
Drying yields Dry Part.
```

</details>

`{for: {kind: model}, must: {exists: {kind: process, name: Mixing, position: first}}}`

> The model contains at least one process named "Mixing" that is the first subprocess of its in-zoom.

<details><summary>Models</summary>

```
== 0 reports
Assembling zooms into Mixing and Painting, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
== 1 report
Assembling zooms into Painting and Mixing, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
```

</details>

`{for: {kind: process, parallel: true}, must_not: exist}`

*each parallel subprocess is reported*

> No process that runs in parallel with another subprocess is allowed.

<details><summary>Models</summary>

```
== 0 reports
Assembling zooms into Mixing and Painting, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
== 2 reports
Assembling zooms into parallel Mixing and Cutting, and Painting, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Cutting consumes Sheet.
Cutting yields Part.
Painting consumes Primer.
Painting yields Painted Part.
```

</details>

`{for: {kind: model}, must: {exists: {kind: process, parallel: false}, min: 3}}`

*parallel false: also a process outside every in-zoom (Assembling)*

> The model contains at least 3 processes that do not run in parallel with another subprocess.

<details><summary>Models</summary>

```
== 0 reports
Assembling zooms into Mixing and Painting, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Painting consumes Primer.
Painting yields Painted Part.
== 1 report
Assembling zooms into parallel Mixing and Cutting, and Painting, in that sequence.
Mixing consumes Pigment.
Mixing yields Primer.
Cutting consumes Sheet.
Cutting yields Part.
Painting consumes Primer.
Painting yields Painted Part.
```

</details>

## links counted in SPARQL: change, invocation, exception

`{for: {kind: process}, must: {link: invocation, max: 0}}`

> Every process invokes no process (invocation link).

<details><summary>Models</summary>

```
== 0 reports
Printing consumes Paper.
Printing yields Page.
== 1 report
Printing consumes Paper.
Printing yields Page.
Printing invokes Binding.
Binding consumes Page.
Binding yields Book.
```

</details>

`{for: {kind: process, name: Binding}, must: {link: invoked, with: {name: Printing}}}`

> Every process named "Binding" is invoked by at least one process named "Printing" (invocation link).

<details><summary>Models</summary>

```
== 0 reports
Printing consumes Paper.
Printing yields Page.
Printing invokes Binding.
Binding consumes Page.
Binding yields Book.
== 1 report
Printing consumes Paper.
Printing yields Page.
Binding consumes Page.
Binding yields Book.
```

</details>

`{for: {kind: process, name: Rush Printing}, must: {link: invocation, min: 1}}`

*Rush Printing is a Printing: it invokes what Printing invokes*

> Every process named "Rush Printing" invokes at least one process (invocation link).

<details><summary>Models</summary>

```
== 0 reports
Printing consumes Paper.
Printing yields Page.
Printing invokes Binding.
Binding consumes Page.
Binding yields Book.
Rush Printing is a Printing.
Rush Printing consumes Fee.
Rush Printing yields Receipt.
== 1 report
Printing consumes Paper.
Printing yields Page.
Rush Printing is a Printing.
Rush Printing consumes Fee.
Rush Printing yields Receipt.
```

</details>

`{for: {kind: process, name: Printing}, must: {link: exception, min: 1}}`

> Every process named "Printing" has a time exception handled by at least one process (exception link).

<details><summary>Models</summary>

```
== 0 reports
Printing consumes Paper.
Printing yields Page.
Repairing occurs if duration of Printing exceeds 5 min.
Repairing consumes Toner.
Repairing yields Report.
== 1 report
Printing consumes Paper.
Printing yields Page.
```

</details>

`{for: {kind: process, name: Repairing}, must: {link: handles_exception, only: {name: Printing}}}`

> Every process named "Repairing" handles a time exception only of processes named "Printing" (exception link).

<details><summary>Models</summary>

```
== 0 reports
Printing consumes Paper.
Printing yields Page.
Repairing occurs if duration of Printing exceeds 5 min.
Repairing consumes Toner.
Repairing yields Report.
== 1 report
Printing consumes Paper.
Printing yields Page.
Copying consumes Paper.
Copying yields Copy.
Repairing occurs if duration of Copying exceeds 5 min.
Repairing consumes Toner.
Repairing yields Report.
```

</details>

`{for: {kind: process}, must: {link: change, max: 1}}`

> Every process changes at most one object (change link).

<details><summary>Models</summary>

```
== 0 reports
Book can be available or lent.
Lending changes Book from available to lent.
Lending yields Loan Record.
== 1 report
Book can be available or lent.
Card can be valid or used.
Lending changes Book from available to lent, and Card from valid to used.
Lending yields Loan Record.
```

</details>

`{for: {kind: object, name: Book}, must: {link: change, min: 1}}`

*an effect link is not a change link*

> Every object named "Book" is changed by at least one process (change link).

<details><summary>Models</summary>

```
== 0 reports
Book can be available or lent.
Lending changes Book from available to lent.
Lending yields Loan Record.
== 1 report
Lending affects Book.
Lending yields Loan Record.
```

</details>

`{for: {kind: process, has: {link: invocation}}, must: {link: result, min: 1}}`

> Every process that invokes a process yields at least one object (result link).

<details><summary>Models</summary>

```
== 0 reports
Printing consumes Paper.
Printing yields Page.
Printing invokes Binding.
Binding consumes Page.
Binding yields Book.
== 1 report
Printing consumes Paper.
Printing affects Printer.
Printing invokes Binding.
Binding consumes Page.
Binding yields Book.
```

</details>

`{for: {kind: model}, must: {exists: {kind: process, has: {link: invoked}}}}`

> The model contains at least one process that is invoked by a process.

<details><summary>Models</summary>

```
== 0 reports
Printing consumes Paper.
Printing yields Page.
Printing invokes Binding.
Binding consumes Page.
Binding yields Book.
== 1 report
Printing consumes Paper.
Printing yields Page.
```

</details>

## comparison of two numbers (more_than, fewer_than, as_many_as, at_least_as_many_as, at_most_as_many_as)

`{for: {kind: process}, must: {link: consumption, more_than: result}}`

> Every process consumes more objects than it yields (consumption links and result links).

<details><summary>Models</summary>

```
== 0 reports
Mixing consumes Flour.
Mixing consumes Water.
Mixing yields Dough.
== 2 reports
Mixing consumes Flour.
Mixing consumes Water.
Mixing yields Dough.
Packing consumes Box.
Packing yields Parcel.
Packing yields Label.
Baking consumes Dough.
Baking yields Bread.
```

</details>

`{for: {kind: process}, must: {link: consumption, at_least_as_many_as: result}}`

> Every process consumes at least as many objects as it yields (consumption links and result links).

<details><summary>Models</summary>

```
== 0 reports
Mixing consumes Flour.
Mixing consumes Water.
Mixing yields Dough.
Baking consumes Dough.
Baking yields Bread.
== 1 report
Packing consumes Box.
Packing yields Parcel.
Packing yields Label.
```

</details>

`{for: {kind: object, name: Dough}, must: {link: consumption, as_many_as: result}}`

*an object; a link counted in SPARQL (invocation)*

> Every object named "Dough" is consumed by as many processes as it is yielded by (consumption links and result links).

<details><summary>Models</summary>

```
== 0 reports
Mixing consumes Flour.
Mixing yields Dough.
Baking consumes Dough.
Baking yields Bread.
== 1 report
Mixing consumes Flour.
Mixing yields Dough.
```

</details>

`{for: {kind: process, name: Mixing}, must: {link: invocation, fewer_than: consumption}}`

> Every process named "Mixing" invokes fewer processes than it consumes (invocation links and consumption links).

<details><summary>Models</summary>

```
== 0 reports
Mixing consumes Flour.
Mixing consumes Water.
Mixing yields Dough.
== 1 report
Mixing consumes Flour.
Mixing consumes Water.
Mixing yields Dough.
Mixing invokes Baking.
Mixing invokes Cooling.
Baking consumes Dough.
Baking yields Bread.
Cooling consumes Bread.
Cooling yields Cool Bread.
```

</details>

`{for: {kind: model}, must: {exists: {kind: object}, more_than: {kind: process}}}`

> The model contains more objects than processes.

<details><summary>Models</summary>

```
== 0 reports
Mixing consumes Flour.
Mixing consumes Water.
Mixing yields Dough.
== 1 report
Mixing consumes Flour.
Mixing yields Dough.
Baking affects Dough.
Cooling affects Dough.
```

</details>

`{for: {kind: opd, name: SD}, must: {shows: {kind: object}, at_most_as_many_as: {kind: process}}}`

> Every OPD named "SD" shows at most as many objects as processes.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Shop
SD: Shop
Ordering consumes Cart.
Ordering yields Order.
Shipping is environmental.
Shipping affects Order.
== 1 report
OPL specification of Shop
SD: Shop
Ordering consumes Cart.
Ordering yields Order.
```

</details>

## name relations (letter case ignored; a feature by its own name)

`{for: {kind: process}, must: {name_contains_name_of: {link: result}}}`

*{link: K}: a thing without such a link is reported*

> The name of every process contains the name of an object it yields.

<details><summary>Models</summary>

```
== 0 reports
Invoice Printing consumes Order Data.
Invoice Printing yields Invoice.
== 1 report
Invoice Printing consumes Order Data.
Invoice Printing yields Invoice.
Packing consumes Invoice.
Packing yields Parcel.
```

</details>

`{for: {kind: thing, feature: attribute}, must: {name_starts_with_name_of: exhibitor}}`

*exhibitor, whole, general: only things that have one are checked*

> The name of every thing that is an attribute of a thing starts with the name of the thing that exhibits it.

<details><summary>Models</summary>

```
== 0 reports
Order exhibits Order Price.
Pricing consumes Order.
Pricing yields Invoice.
== 2 reports
Order exhibits Price and Weight.
Pricing consumes Order.
Pricing yields Invoice.
```

</details>

`{for: {kind: thing, is_a: Order}, must: {name_ends_with_name_of: general}}`

> The name of every thing that is "Order" or a specialization of it ends with the name of its general.

<details><summary>Models</summary>

```
== 0 reports
Rush Order is an Order.
Pricing consumes Order.
Pricing yields Invoice.
== 1 report
Express Delivery is an Order.
Pricing consumes Order.
Pricing yields Invoice.
```

</details>

`{for: {kind: thing, part_of: Car}, must: {name_starts_with_name_of: whole}}`

> The name of every thing that is a part of "Car" starts with the name of the thing it is a part of.

<details><summary>Models</summary>

```
== 0 reports
Car consists of Car Engine.
Driving requires Car.
Driving yields Distance.
== 1 report
Car consists of Engine.
Driving requires Car.
Driving yields Distance.
```

</details>

`{for: {kind: object}, must: {no_similar_name: true}}`

*reported once: at the singular, or at the first name in alphabetical order*

> The name of every object differs from the name of every other object by more than a final s (or es) or letter case.

<details><summary>Models</summary>

```
== 0 reports
Lending consumes Book.
Lending yields Loan Record.
== 1 report
Lending consumes Book.
Lending yields Books.
== 1 report
Packing consumes Box.
Packing yields Boxes.
== 1 report
Printing consumes PDF File.
Printing yields Pdf File.
```

</details>

`{for: {kind: object}, must: {no_similar_name: final_s}}`

> The name of every object differs from the name of every other object by more than a final s (or es).

<details><summary>Models</summary>

```
== 0 reports
Printing consumes PDF File.
Printing yields Pdf File.
== 1 report
Lending consumes Book.
Lending yields Books.
```

</details>

`{for: {kind: thing, feature: true}, must_not: exist}`

*the selector field feature: exhibited by a thing (true, false, attribute, operation)*

> No thing that is a feature of a thing is allowed.

<details><summary>Models</summary>

```
== 0 reports
Pricing consumes Order.
Pricing yields Invoice.
== 2 reports
Order exhibits Price and Weight.
Pricing consumes Order.
Pricing yields Invoice.
```

</details>

## shown in OPDs (shown_in: labels or parent; needs OPD paragraphs)

`{for: {kind: object, in: SD1}, must: {shown_in: SD}}`

> Every object shown in SD1 is shown in SD.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Clinic
SD: Clinic
Doctor handles Treating.
Treating consumes Referral.
Treating yields Prescription.
SD1: Treating in-zoomed
SD is refined by in-zooming Treating in SD1.
Treating zooms into Examining and Prescribing, in that sequence.
Doctor handles Examining.
Doctor handles Prescribing.
Examining consumes Referral.
Examining yields Prescription.
Prescribing affects Prescription.
== 1 report
OPL specification of Clinic
SD: Clinic
Doctor handles Treating.
Treating consumes Referral.
Treating yields Prescription.
SD1: Treating in-zoomed
SD is refined by in-zooming Treating in SD1.
Treating zooms into Examining and Prescribing, in that sequence.
Doctor handles Examining.
Doctor handles Prescribing.
Examining consumes Referral.
Examining yields Diagnosis.
Prescribing consumes Diagnosis.
Prescribing yields Prescription.
// without OPD paragraphs not checked
== 0 reports
Doctor handles Treating.
Treating consumes Referral.
Treating yields Prescription.
```

</details>

`{for: {kind: object}, must: {shown_in: parent}}`

> Every object is shown also in the parent OPD of every OPD it is shown in.

<details><summary>Models</summary>

```
== 0 reports
OPL specification of Clinic
SD: Clinic
Doctor handles Treating.
Treating consumes Referral.
Treating yields Prescription.
SD1: Treating in-zoomed
SD is refined by in-zooming Treating in SD1.
Treating zooms into Examining and Prescribing, in that sequence.
Doctor handles Examining.
Doctor handles Prescribing.
Examining consumes Referral.
Examining yields Prescription.
Prescribing affects Prescription.
== 1 report
OPL specification of Clinic
SD: Clinic
Doctor handles Treating.
Treating consumes Referral.
Treating yields Prescription.
SD1: Treating in-zoomed
SD is refined by in-zooming Treating in SD1.
Treating zooms into Examining and Prescribing, in that sequence.
Doctor handles Examining.
Doctor handles Prescribing.
Examining consumes Referral.
Examining yields Diagnosis.
Prescribing consumes Diagnosis.
Prescribing yields Prescription.
```

</details>

## cycles of invocation links (2 to 5 processes; a process that invokes itself is not counted)

`{for: {kind: process}, must: {no_cycle: invocation}}`

> Every process is on no cycle of invocation links through other processes (2 to 5 processes; a process that invokes itself is not counted).

<details><summary>Models</summary>

```
== 0 reports
Printing consumes Paper.
Printing yields Page.
Binding consumes Page.
Binding yields Book.
Printing invokes Binding.
== 2 reports
Printing consumes Paper.
Printing yields Page.
Binding consumes Page.
Binding yields Book.
Printing invokes Binding.
Binding invokes Printing.
== 3 reports
Printing consumes Paper.
Printing yields Page.
Binding consumes Page.
Binding yields Book.
Printing invokes Binding.
Binding invokes Checking.
Checking invokes Printing.
Checking consumes Book.
Checking yields Report.
== 0 reports
Printing consumes Paper.
Printing yields Page.
Binding consumes Page.
Binding yields Book.
Printing invokes itself.
```

</details>

`{for: {kind: process, subprocess_of: Assembling}, must: {name_ends_with_name_of: zoomed}}`

*zoomed: the in-zoomed process of a subprocess*

> The name of every process that is a subprocess of "Assembling" ends with the name of the process it is a subprocess of.

<details><summary>Models</summary>

```
== 0 reports
Assembling zooms into Part Assembling and Box Assembling, in that sequence.
Part Assembling consumes Part.
Part Assembling yields Unit.
Box Assembling consumes Unit.
Box Assembling yields Boxed Unit.
== 1 report
Assembling zooms into Part Assembling and Boxing, in that sequence.
Part Assembling consumes Part.
Part Assembling yields Unit.
Boxing consumes Unit.
Boxing yields Boxed Unit.
```

</details>
