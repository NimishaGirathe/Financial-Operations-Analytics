/* ============================================================================
 * Essbase BSO Calculation Script: FINOPS.SaaS_PL
 * Purpose: Aggregate subledger actuals & forecasts across Entity/Segment,
 *          recalculate SaaS Two-Pass ratios, and compute Actual vs Budget variances.
 * ============================================================================ */
SET UPDATECALC OFF;
SET AGGMISSG ON;
SET CACHE HIGH;

FIX ("FY24", "FY25", @RELATIVE("Total_Global", 0), @RELATIVE("Total_Segments", 0))
    /* 1. Roll up Period quarters and sparse Entity/Segment hierarchies */
    CALC DIM ("Period");
    AGG ("Entity", "Segment");

    /* 2. Compute FP&A Actual vs Budget Dollar and Percentage Variance */
    "Var_Act_vs_Bud" = "Actual" - "Budget";
    "Var_Pct" = @VARPER("Actual", "Budget");
ENDFIX

/* 3. Two-Pass recalculation for non-additive SaaS KPIs & Margins at parent levels */
FIX ("FY24", "FY25")
    CALC TWOPASS;
ENDFIX
