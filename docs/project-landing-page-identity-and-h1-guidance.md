# Project Landing-Page Identity and H1 Guidance

**Status:** operational editorial and implementation guidance for DIO/ODI-related project websites.  
**Scope:** primary project, product, research-initiative, and application landing pages.  
**Authority:** this document is not a new SKOS concept, vocabulary constraint, ontology axiom, or universal web standard.

## 1. Principle

A landing page's primary H1 should make the page's principal subject recognisable. When the page introduces a named project, product, research initiative, or application, its identity should be apparent in the H1 itself.

This is an **identity-alignment principle, not a string-equality rule**. The H1 does not have to reproduce the full registered entity name character for character. Depending on the context, a clear established short name, acronym, accepted label, or a composed headline can identify the subject adequately.

Examples of useful patterns include:

- `DIO to DIO: when framework studies itself` — project name followed by an editorial statement.
- `DIO/ODI: Novým objektem optimalizace není stránka. Je jím entita.` — established abbreviation followed by a proposition.
- `Agentic Entity Resolution Guardrail Planner: Investigate the change before you recommend it.` — product identity followed by its value proposition.
- `Mapping Digital Optimizations in AI-Mediated Environments` — descriptive project name that identifies the work without a separate prefix.

These are examples, not mandatory templates. Do not append a project name mechanically when it makes a headline awkward, repetitive, misleading, or longer without improving identification.

## 2. Scope and the page's actual subject

Apply the principle when the page is an entry point whose main function is to introduce one identifiable project, product, application, or research initiative.

Do not automatically propagate the parent website or organisation name into every H1 on the site. A report page should identify the report; a methodology page should identify the methodology; a vocabulary page should identify the vocabulary; a catalogue should identify the collection or subject it presents. The focal entity can therefore differ between the homepage and its child resources.

The rule is not automatically applicable to:

- individual articles, reports, papers, or publication manifestations;
- resource pages whose primary subject is a distinct child entity;
- indexes or catalogues containing several peer-level entities;
- application interfaces where the first heading is task- or state-specific rather than a project landing-page heading.

For these cases, identify the actual page subject. Do not prefix every child page with the site's brand merely to satisfy a homepage convention.

## 3. Keep identity and headline fields distinct

The following data roles are related but not interchangeable:

| Field | Role | Guidance |
|---|---|---|
| Entity or website `name` | Identifies the project, product, website, or resource as an entity | Preserve the canonical identity label appropriate to that entity. |
| Visible H1 / `headline` | Names or frames the subject of this particular page | Should make the focal subject recognisable; may include an editorial claim or descriptive qualifier. |
| HTML `<title>` | Browser and search-result title | May be shorter, longer, or differently composed for its own purpose. |
| Open Graph / social title | Social-sharing presentation | May follow the H1, but exact equality is not mandatory. |
| LLM discovery description | Machine-readable orientation to a site or resource | Include the homepage H1 when the generator has a reliable source for it; do not infer or hand-maintain a potentially stale duplicate. |

For Schema.org, use `headline` for the page's authored headline where appropriate. Do not overwrite `WebSite.name`, `Organization.name`, `Product.name`, or another entity's `name` merely to make it equal to the H1. Preserve the distinctions in the relevant schema type.

A sitemap does not normally carry page headlines; do not add redundant sitemap data solely to replicate an H1.

## 4. Source of truth

Each repository should use the source of truth that fits its existing build architecture:

- If the visible H1 is authored directly in HTML and is the authoritative value, keep it there.
- If the page is generated from a configuration or metadata registry, keep the editorial headline in that existing canonical source and generate dependent outputs from it.
- If a resolved metadata manifest is derived by extracting the authored H1, treat that manifest as a derived representation, not a second editorial source.
- For multilingual pages, maintain a deliberate headline for each published language. Do not compare translated versions with one shared English string or assume literal translations.
- Do not introduce a new global headline registry or duplicate configuration field unless the project has a concrete need for it.

The same value may legitimately appear in several generated artifacts (for example, visible HTML, Schema.org `headline`, a resolved-page manifest, and an LLM discovery file). Those copies should be generated or validated against the repository's chosen source of truth.

## 5. Validation: strict about integrity, flexible about meaning

Validation should distinguish deterministic technical consistency from editorial judgement.

### Level A — structural integrity

Where the page template defines a primary H1, verify that it exists and has visible, non-empty text. A template may enforce one primary H1 where that is its established document structure. Do not impose an unqualified exactly-one-H1 rule across every page type or rendering system without checking the template and its semantics.

### Level B — source-to-output consistency

When a repository explicitly declares a canonical page headline in configuration or metadata, it is appropriate for CI to verify that the rendered visible H1 and generated `headline` representations match that authored value. Normalize markup when extracting visible text (for example, a `span`, `em`, or other inline element should not make otherwise identical text fail).

This equality check is between the **rendered H1 and its explicitly declared headline source**. It is not a requirement that the H1 equal the entity's registered `name`, the HTML `<title>`, or the Open Graph title.

Where the HTML itself is the canonical source, validate derived metadata against the extracted H1 rather than requiring a duplicate configuration field.

For multilingual sites, validate each locale against its own source value and the page's declared language.

### Level C — identity adequacy review

Whether a heading identifies the intended entity is a semantic question. Review it in context rather than using a brittle substring test.

A reviewer should be able to answer:

1. What is the principal entity or resource introduced by this page?
2. Can a reader identify that subject from the H1 without relying solely on the navigation, logo, URL, browser title, or an unrelated paragraph?
3. Is the name, accepted short form, acronym, or descriptive formulation sufficiently unambiguous in this context?
4. Does the wording remain natural and accurate, without conflating the project with its parent organisation, a framework component, or a related resource?

Do not create a CI rule that blindly requires the complete entity name to occur as a literal substring of the H1. Such a test cannot reliably distinguish a meaningful identity-bearing headline from an awkward prefix, and it can reject valid abbreviations, translations, or descriptive names.

## 6. Exceptions and review

An exception is appropriate when the page has no single focal entity, when its information architecture makes a different subject primary, or when an established product or publication convention requires another form.

Record a short reason in the repository's existing documentation or metadata when an exception is non-obvious. Do not add a blanket opt-out switch that silently disables all checks. Keep structural checks where they remain meaningful, even when the identity-alignment review is not applicable.

A change to the homepage H1 should trigger a review of the outputs that actually depend on it: visible HTML, any explicit page `headline`, resolved metadata, and LLM discovery files where generated. It should not trigger automatic edits to unrelated report headings, every Schema.org `name`, or every title/social field.

## 7. Adoption checklist

When creating or materially revising a project landing page:

- Identify the page's actual focal entity and the canonical identity label used for it.
- Write a natural H1 that makes that identity recognisable; do not apply a fixed prefix template.
- Choose one repository-local source of truth for the authored H1.
- Keep entity `name` and page `headline` semantically distinct.
- Add deterministic checks only for declared source-to-output relationships.
- Review identity adequacy editorially; do not attempt to automate it with substring matching.
- Propagate the H1 only to generated representations that have a real headline field or discovery purpose.
- Keep exceptions and language variants explicit where needed.

The objective is stable identity reconstruction without forcing every project, page, or language into the same headline shape.
