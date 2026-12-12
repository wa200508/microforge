using TOML
using Printf

const Cell = Union{Missing, Float64}
const ID = r"\A[A-Za-z][A-Za-z0-9_-]{0,23}\z"
const NUMBER = r"\A[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\z"
const TMAX = 10^12
const HEADER = "scope\tname\tchannel\ttime\tvalue\tmean\tsd\tarea\tvalid"

require(ok) = ok || throw(ArgumentError("invalid input"))

function table(value, names)
    require(value isa AbstractDict && Set(keys(value)) == Set(names))
    value
end

function bounded(value, lo, hi)
    require(value isa Integer && !(value isa Bool) && lo <= value <= hi)
    Int(value)
end

function vector(value, lo, hi)
    require(value isa AbstractVector && lo <= length(value) <= hi)
    value
end

function tag(value)
    require(value isa String && occursin(ID, value))
    value
end

function cell(token)
    require(token isa String)
    isempty(token) && return missing
    token == "NaN" && return NaN
    require(occursin(NUMBER, token))
    result = tryparse(Float64, token)
    require(result !== nothing && isfinite(result) && abs(result) <= 10^9)
    result
end

function load_flux(path)
    root = table(TOML.parsefile(path), ("grid", "channels", "stations"))
    raw = table(root["grid"], ("start", "stop", "step", "window", "max_gap"))
    start = bounded(raw["start"], -TMAX, TMAX)
    stop = bounded(raw["stop"], -TMAX, TMAX)
    step = bounded(raw["step"], 1, TMAX)
    window = bounded(raw["window"], 1, 1024)
    gap = bounded(raw["max_gap"], 0, 2TMAX)
    axis = start:step:stop
    require(1 <= length(axis) <= 1024)
    channels = map(tag, vector(root["channels"], 1, 8))
    require(allunique(channels))
    stations = map(vector(root["stations"], 0, 32)) do station
        data = table(station, ("name", "group", "times", "values"))
        times = [bounded(t, -TMAX, TMAX) for t in vector(data["times"], 0, 4096)]
        require(allunique(times))
        values = vector(data["values"], length(times), length(times))
        order = sortperm(times)
        matrix = Matrix{Cell}(undef, length(times), length(channels))
        for (i, row_index) in enumerate(order)
            for (j, token) in enumerate(vector(values[row_index], length(channels), length(channels)))
                matrix[i, j] = cell(token)
            end
        end
        (name=tag(data["name"]), group=tag(data["group"]), times=times[order], matrix=matrix)
    end
    require(allunique(s.name for s in stations))
    (; axis, step, window, gap, channels, stations=sort(stations; by=s -> s.name))
end

function grid_values(station, job)
    width = length(job.channels)
    grid = Matrix{Cell}(missing, length(job.axis), width)
    cursor = 1
    observations = length(station.times)
    for (row, time) in enumerate(job.axis)
        while cursor <= observations && station.times[cursor] < time
            cursor += 1
        end
        cursor > observations && break
        upper = station.times[cursor]
        if upper == time
            grid[row, :] .= station.matrix[cursor, :]
        elseif cursor > 1
            lower = station.times[cursor - 1]
            if upper - lower <= job.gap
                fraction = (time - lower) / (upper - lower)
                for channel in 1:width
                    a, b = station.matrix[cursor - 1, channel], station.matrix[cursor, channel]
                    if !ismissing(a) && !ismissing(b)
                        grid[row, channel] = isnan(a) || isnan(b) ? NaN : a + fraction * (b - a)
                    end
                end
            end
        end
    end
    grid
end

function stable_sum(values)
    total, error = 0.0, 0.0
    for value in values
        next = total + value
        error += abs(total) >= abs(value) ? (total - next) + value : (value - next) + total
        total = next
    end
    total + error
end

function statistics(values)
    present = collect(skipmissing(values))
    count = count_finite(present)
    any(isnan, present) && return NaN, NaN, count
    count == 0 && return missing, missing, count
    mean = stable_sum(present) / count
    count == 1 && return mean, missing, count
    variance = stable_sum((x - mean)^2 for x in present) / (count - 1)
    mean, sqrt(variance), count
end

count_finite(values) = count(isfinite, values)
isreading(value) = !ismissing(value) && isfinite(value)

function grouped(matrices)
    [first(statistics(m[index] for m in matrices)) for index in CartesianIndices(first(matrices))]
end

function number(value)
    ismissing(value) && return "NA"
    isnan(value) && return "NaN"
    iszero(value) && return "0"
    @sprintf("%.12g", value)
end

function emit(scope, name, matrix, job)
    for (column, channel) in enumerate(job.channels)
        area, correction = 0.0, 0.0
        for (row, time) in enumerate(job.axis)
            value = matrix[row, column]
            lower = max(1, row - job.window + 1)
            mean, sd, count = statistics(@view matrix[lower:row, column])
            if row > 1 && isreading(value) && isreading(matrix[row - 1, column])
                segment = job.step * (value + matrix[row - 1, column]) / 2
                adjusted = segment - correction
                new_area = area + adjusted
                correction = (new_area - area) - adjusted
                area = new_area
            end
            println(join((scope, name, channel, time, number(value), number(mean),
                          number(sd), number(area), count), '\t'))
        end
    end
end

function main()
    job = try
        require(length(ARGS) == 1)
        load_flux(only(ARGS))
    catch
        println(stderr, "invalid input")
        return 2
    end
    println(HEADER)
    assemblies = Dict{String, Vector{Matrix{Cell}}}()
    for station in job.stations
        grid = grid_values(station, job)
        emit("station", station.name, grid, job)
        push!(get!(assemblies, station.group, Matrix{Cell}[]), grid)
    end
    for group in sort!(collect(keys(assemblies)))
        emit("group", group, grouped(assemblies[group]), job)
    end
    0
end

exit(main())
