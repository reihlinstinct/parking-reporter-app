package io.github.reihlinstinct.reporter

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * #1119: AppShell may not own the database lifetime itself any more.
 *
 * Same source-scan style as [AppShellDispatcherPinTest], and it runs in the ordinary unit-test job:
 * no emulator, no Android, no new CI wiring. It guards the shape that makes the disposal race
 * impossible - one owner, every operation through it, and a close that is requested, not performed.
 */
class AppShellLedgerAccessPinTest {
    private val source = File("src/main/java/io/github/reihlinstinct/reporter/ui/AppShell.kt").readText()

    @Test fun theSessionIsTheOnlyOwnerOfTheDatabase() {
        assertEquals("the database must be opened once, by the session",
            1, Regex("""ReportDatabase\.open\(""").findAll(source).count())
        assertEquals("the dao must be taken once, by the session",
            1, Regex("""database\.reports\(\)""").findAll(source).count())
        assertEquals("the database must be closed once, by the session",
            1, Regex("""database\.close\(\)""").findAll(source).count())
    }

    @Test fun everyLedgerOperationGoesThroughTheSession() {
        val routed = Regex("""ledger\.withLedger""").findAll(source).count()
        assertTrue("expected the shell to route its ledger work through the session, found $routed", routed >= 6)
        assertEquals("no ledger call may sit inside a raw IO context",
            0, Regex("""withContext\(Dispatchers\.IO\)\s*\{\s*(database\.|checkNotNull\(ledger\.)""",
                RegexOption.DOT_MATCHES_ALL).findAll(source).count())
    }

    @Test fun disposalRequestsTheCloseInsteadOfClosing() {
        assertEquals("disposal must request the close exactly once",
            1, Regex("""ledger\.requestClose\(\)""").findAll(source).count())
        assertEquals("disposal must not close the database directly",
            0, Regex("""onDispose\s*\{\s*database\.close""").findAll(source).count())
    }
}
