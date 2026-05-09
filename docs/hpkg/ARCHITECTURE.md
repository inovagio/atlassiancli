# Hpkg — Architecture

**Status:** _<draft / accepted / superseded>_
**Owner:** _<name / team>_
**Last reviewed:** _<YYYY-MM-DD>_

## Executive summary

_<3-5 sentences: what it is, what it does, what it depends on, what its primary contracts are.>_

## System diagram

```
_<text or asciidiagram showing major components and their relationships>_
```

## Components

### _<Component A>_

_<purpose, responsibilities, what it owns, what it doesn't.>_

### _<Component B>_

_<purpose, responsibilities, what it owns, what it doesn't.>_

## Bounded contexts

| Context | Owns | Depends on |
|---|---|---|
| _<context-1>_ | _<...>_ | _<...>_ |

## External contracts

_<APIs the product exposes, on-disk formats, message-bus topics. Each gets a line.>_

## Key invariants

- _<invariant 1>_
- _<invariant 2>_

## Open questions

- _<open arch question with owner + due date>_

## References

- [`DESIGN_SPEC.md`](DESIGN_SPEC.md)
- [`adrs/`](adrs/)
