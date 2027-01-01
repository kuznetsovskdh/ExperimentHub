from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, FiniteFloat

from stats.design import allocate_strata, ratio_test, sequential, stratified

router = APIRouter(prefix="/stats", tags=["design"])
Sample = Annotated[list[FiniteFloat], Field(min_length=2)]


class Design(BaseModel):
    alpha: float = Field(default=.05, ge=1e-10, lt=1)


class Pairs(Design):
    control: list[tuple[FiniteFloat, FiniteFloat]]
    treatment: list[tuple[FiniteFloat, FiniteFloat]]


class Plan(Design):
    control: Sample
    treatment: Sample
    looks: list[int] = Field(min_length=1, max_length=100)


class Strata(Design):
    control: dict[str, Sample]
    treatment: dict[str, Sample]
    weights: dict[str, FiniteFloat] | None = None


class Cohort(BaseModel):
    strata: dict[str, str]
    seed: int = Field(ge=0)


def calculate(func, data):
    try:
        return func(**data.model_dump())
    except (ValueError, OverflowError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/ratio")
def ratio(data: Pairs):
    return calculate(ratio_test, data)


@router.post("/sequential")
def interim(data: Plan):
    return calculate(sequential, data)


@router.post("/stratified")
def standardized(data: Strata):
    return calculate(stratified, data)


@router.post("/allocate-strata")
def allocate(data: Cohort):
    return calculate(allocate_strata, data)
