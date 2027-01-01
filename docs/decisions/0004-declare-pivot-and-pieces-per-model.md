# Declare pivot and pieces per model

Status: accepted

## Context

The gate was run on 20 published models that are known to be sound. All of them failed. Modules that snap to a grid have their pivot on a corner of the base, and most models are built from several closed pieces. The limits file had one tolerance and one number of pieces for the whole batch, so the only way to accept the models was to loosen both rules until they no longer found anything.

## Decision

An entry of `models` can declare `pivot` (`base-centre` or `base-corner`), `pivot_tolerance_m` and `max_islands`. A declared value applies to that file only. The general values stay as strict as before, and a model that is not declared is measured against them.

## Consequences

The expected number of pieces is written down per model, so one piece more than declared is an error. The person who writes the limits file has to know how each model is built; the gate does not guess it.
