The original code subtracts two nearly equal second moments in binary64.
That subtraction discards the small variance, and squaring very large
readings can overflow. Python's statistics functions compute an exact
rational sum of deviations for finite binary floating-point inputs,
then round the final statistic to a float.
