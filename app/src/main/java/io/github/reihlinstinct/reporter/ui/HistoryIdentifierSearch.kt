package io.github.reihlinstinct.reporter.ui

/** Search the locally saved city identifiers without changing their values, order, or row indexes. */
internal fun matchingHistoryIdentifiers(identifiers: List<String>, query: String): List<IndexedValue<String>> {
    val needle = query.trim()
    return identifiers.withIndex().filter { needle.isEmpty() || it.value.contains(needle, ignoreCase = true) }
}
