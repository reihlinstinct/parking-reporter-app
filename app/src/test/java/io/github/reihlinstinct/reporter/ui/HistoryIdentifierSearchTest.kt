package io.github.reihlinstinct.reporter.ui

import org.junit.Assert.assertEquals
import org.junit.Test

class HistoryIdentifierSearchTest {
    private val ids = listOf("CASE-A", "Web-b0", "CASE-C", "Web-b0")

    @Test fun keepsExactValuesAndOriginalIndicesForMatchingRows() {
        assertEquals(listOf(IndexedValue(1, "Web-b0"), IndexedValue(3, "Web-b0")),
            matchingHistoryIdentifiers(ids, "  B0  "))
    }

    @Test fun emptySearchKeepsOriginalOrder() {
        assertEquals(ids.withIndex().toList(), matchingHistoryIdentifiers(ids, " "))
    }

    @Test fun unrelatedQueryDoesNotMatch() {
        assertEquals(emptyList<IndexedValue<String>>(), matchingHistoryIdentifiers(ids, "unknown"))
    }
}
