# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Primary:** recruiters and engineers who open this portfolio project for a few minutes, often on a phone, and decide whether its author can build serious AI systems.
- **Role they play in the demo:** the person at a company who approves supplier invoices.

## Product Purpose

A team of AI agents processes supplier invoices. Routine ones are paid. Risky ones stop until a person signs. Success is a visitor who runs one case, sees it stop, signs it, and understands why in under two minutes.

## Positioning

The AI can propose an action but never approve one. Ordinary code decides what may run alone, using the company's own records.

## Operating Context

- Landing page, a shared desk of 12 sample invoices, a case page with the approval, a step-by-step replay, and a measurements page.
- One shared demo desk. No login. It resets every day.

## Capabilities and Constraints

- Every action goes through the API. The site cannot pay anything itself.
- Risk levels: low, medium, high (one approval), critical (approval, typed reason and a tick).
- The demo AI is scripted. The site must say so wherever it is used.
- All companies, invoices and payments are fictional. This must stay visible.

## Evidence

Only numbers in `apps/api/results/`. Nothing else may be claimed.

## Accessibility

Keyboard use throughout, WCAG AA contrast, reduced motion respected, works at 360 px wide.

## Voice

Plain, short sentences that a non-native English speaker reads easily.

<!-- Source: PROJECT_BRIEF.md, approved by the owner. Audience details are inferred from it. -->
