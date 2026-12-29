package io.github.reihlinstinct.reporter.core

import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import io.github.reihlinstinct.reporter.core.RuntimeTranslation.Source
import io.github.reihlinstinct.reporter.core.RuntimeTranslation.Purpose
import io.github.reihlinstinct.reporter.core.RuntimeTranslation.Status
import io.github.reihlinstinct.reporter.core.RuntimeTranslation.Refusal
import io.github.reihlinstinct.reporter.core.RuntimeTranslation.Request
import io.github.reihlinstinct.reporter.core.RuntimeTranslation.Completion
import io.github.reihlinstinct.reporter.core.RuntimeTranslation.LanguagePolicy
import io.github.reihlinstinct.reporter.core.RuntimeTranslation.QualificationPolicy
import io.github.reihlinstinct.reporter.core.RuntimeTranslation.Outgoing
import io.github.reihlinstinct.reporter.core.RuntimeTranslation.State

/** Exercises the REAL pure core against the same synthetic vectors intended for iOS. No engine. */
class RuntimeTranslationTest {
    private fun fixture() = JSONObject(requireNotNull(javaClass.classLoader!!.getResourceAsStream(
        "runtime-translation/vectors.json")).bufferedReader().use { it.readText() })
    private fun source(j: JSONObject): Source {
        val category = j.getJSONObject("category")
        val path = category.getJSONArray("path")
        return Source(j.getString("report_id"), j.getLong("revision"), j.getString("text"),
            if (j.isNull("actual_language")) null else j.getString("actual_language"), j.getString("ui_language"),
            category.getString("code"), category.getString("name"), (0 until path.length()).map { path.getString(it) },
            j.getLong("facts_revision"), j.getString("template_revision"), j.optString("engine_version", "synthetic-engine-v1"))
    }
    private fun purpose(value: String) = when (value) {
        "category_display" -> Purpose.CATEGORY_DISPLAY
        "description_display" -> Purpose.DESCRIPTION_DISPLAY
        "submission" -> Purpose.SUBMISSION
        else -> error("Unexpected purpose")
    }
    private fun languagePolicy(root: JSONObject): LanguagePolicy {
        val p = root.getJSONObject("language_policy")
        fun values(key: String) = p.getJSONArray(key).let { a -> (0 until a.length()).map { a.getString(it) }.toSet() }
        return LanguagePolicy(values("passthrough"), values("reverse_sources"), p.getString("submission_target"))
    }
    @Test fun sharedVectorsExerciseRealStateAndOutgoingPolicy() {
        val root = fixture()
        val cases = root.getJSONArray("cases")
        assertEquals(25, cases.length())
        val languages = languagePolicy(root)
        var checks = 0
        for (i in 0 until cases.length()) {
            val case = cases.getJSONObject(i)
            var raw = JSONObject(case.getJSONObject("initial").toString())
            var state = State.initial(source(raw))
            val requests = mutableMapOf<String, Request>()
            var qualified = true
            var outgoing: Outgoing? = null
            var outgoingLabel: String? = null
            val events = case.getJSONArray("events")
            for (n in 0 until events.length()) {
                val event = events.getJSONObject(n)
                when (event.getString("op")) {
                    "request" -> {
                        state = state.request(purpose(event.getString("purpose")), event.getString("target_language"))
                        requests[event.getString("request_id")] = state.pending!!
                        outgoing = null; outgoingLabel = null
                    }
                    "change" -> {
                        val changes = event.getJSONObject("changes")
                        for (key in changes.keys()) raw.put(key, changes.get(key))
                        raw.put("revision", state.source.revision + 1)
                        state = state.change(source(raw)); outgoing = null; outgoingLabel = null
                    }
                    "complete" -> {
                        val completion = when (event.getString("result")) {
                            "success" -> Completion.Success(event.getString("text"), event.getString("language"), event.getString("engine_version"))
                            "unavailable" -> Completion.Unavailable
                            else -> Completion.Error
                        }
                        state = state.complete(requests.getValue(event.getString("request_id")), completion)
                        qualified = event.optBoolean("qualified", true) // External test policy input, never engine output.
                    }
                    "attempt_send" -> {
                        val result = state.outgoing(languages, QualificationPolicy { qualified })
                        val expectedLanguageRefusal = when (case.getString("id")) {
                            "unknown_language_never_inherits_ui" -> Refusal.UNKNOWN_LANGUAGE
                            "mixed_language_requires_resolution" -> Refusal.UNSUPPORTED_LANGUAGE
                            else -> null
                        }
                        if (expectedLanguageRefusal != null) {
                            assertEquals(case.getString("id"), Outgoing.Blocked(expectedLanguageRefusal), result)
                        }
                        outgoing = result
                        outgoingLabel = when (result) {
                            is Outgoing.Eligible -> if (result.transformed) "eligible_transformed" else "eligible_passthrough"
                            is Outgoing.Blocked -> when (result.reason) {
                                Refusal.UNKNOWN_LANGUAGE, Refusal.UNSUPPORTED_LANGUAGE -> "blocked_unknown_language"
                                Refusal.NO_SUBMISSION_RESULT -> "blocked_no_submission_result"
                                Refusal.UNQUALIFIED_RESULT -> "blocked_unqualified_result"
                                Refusal.EMPTY_SOURCE -> "blocked_empty_source"
                            }
                        }
                    }
                    "expect" -> for (key in event.keys()) {
                        if (key == "op") continue
                        val actual: Any? = when (key) {
                            "accepted_text" -> state.accepted?.text
                            "authoring_text" -> state.source.text
                            "outgoing_text" -> (outgoing as? Outgoing.Eligible)?.text
                            "send" -> outgoingLabel
                            "status" -> state.status.name.lowercase()
                            else -> error("Unexpected expectation key")
                        }
                        val expected = if (event.isNull(key)) null else event.get(key)
                        assertEquals("${case.getString("id")}: $key", expected, actual); checks++
                    }
                    else -> error("Unexpected event")
                }
            }
        }
        assertEquals(55, checks)
    }
    private fun base() = source(fixture().getJSONArray("cases").getJSONObject(0).getJSONObject("initial"))
    @Test fun callerCannotMutateCapturedCategoryPath() {
        val path = mutableListOf("first")
        val state = State.initial(base().copy(categoryPath = path))
        path.add("injected")
        assertEquals(listOf("first"), state.source.categoryPath)
        try { (state.source.categoryPath as MutableList<String>).add("changed"); fail("mutable snapshot") }
        catch (_: UnsupportedOperationException) { /* expected */ }
    }
    @Test fun tokenFromAnotherIdenticalLifecycleIsIgnored() {
        val first = State.initial(base()).request(Purpose.DESCRIPTION_DISPLAY, "synthetic-target")
        val second = State.initial(base()).request(Purpose.DESCRIPTION_DISPLAY, "synthetic-target")
        assertNotSame(first.pending, second.pending)
        assertSame(first, first.complete(second.pending!!, Completion.Unavailable))
    }
    @Test fun staleRevisionAndDifferentReportAreRefused() {
        val state = State.initial(base())
        for (next in listOf(state.source, state.source.copy(reportId = "different", revision = 2))) {
            try { state.change(next); fail("invalid revision/report accepted") }
            catch (_: IllegalArgumentException) { /* expected */ }
        }
    }
    @Test fun eligibilityRechecksExternalQualificationAndErrorNeverBecomesReady() {
        val languages = languagePolicy(fixture())
        var state = State.initial(base().copy(actualLanguage = languages.reverseSources.first()))
            .request(Purpose.SUBMISSION, languages.submissionTarget)
        state = state.complete(state.pending!!, Completion.Success("synthetic-output", languages.submissionTarget, state.source.engineVersion))
        assertTrue(state.outgoing(languages, QualificationPolicy { true }) is Outgoing.Eligible)
        assertEquals(Outgoing.Blocked(Refusal.UNQUALIFIED_RESULT), state.outgoing(languages, QualificationPolicy { false }))
        state = state.request(Purpose.SUBMISSION, languages.submissionTarget)
        state = state.complete(state.pending!!, Completion.Error)
        assertEquals(Status.ERROR, state.status)
        assertNull(state.accepted)
        assertTrue(state.outgoing(languages, QualificationPolicy { true }) is Outgoing.Blocked)
    }
    @Test fun oldCompletionCannotClearANewerAcceptedResult() {
        var state = State.initial(base()).request(Purpose.DESCRIPTION_DISPLAY, "synthetic-target")
        val old = state.pending!!
        state = state.request(Purpose.DESCRIPTION_DISPLAY, "synthetic-target")
        state = state.complete(state.pending!!, Completion.Success("new-output", "synthetic-target", state.source.engineVersion))
        assertSame(state, state.complete(old, Completion.Error))
        assertEquals("new-output", state.accepted!!.text)
    }
    @Test fun blankSourceCannotBecomePassthroughEligible() {
        val languages = languagePolicy(fixture())
        val state = State.initial(base().copy(text = " ", actualLanguage = languages.passthrough.first()))
        assertEquals(Outgoing.Blocked(Refusal.EMPTY_SOURCE), state.outgoing(languages, QualificationPolicy { true }))
    }
    @Test fun languagePolicyCopiesMutableCallerSets() {
        val passthrough = mutableSetOf("synthetic-pass")
        val reverse = mutableSetOf("synthetic-reverse")
        val policy = LanguagePolicy(passthrough, reverse, "synthetic-target")
        passthrough.clear(); reverse.clear()
        assertEquals(setOf("synthetic-pass"), policy.passthrough)
        assertEquals(setOf("synthetic-reverse"), policy.reverseSources)
    }
    @Test fun outgoingRetainsExactCurrentSourceAndRequestForSeparateReviewBinding() {
        val languages = languagePolicy(fixture())
        var state = State.initial(base().copy(actualLanguage = languages.reverseSources.first()))
            .request(Purpose.SUBMISSION, languages.submissionTarget)
        val request = state.pending!!
        state = state.complete(request, Completion.Success("outgoing-exact\n  text", languages.submissionTarget, state.source.engineVersion))
        val result = state.outgoing(languages, QualificationPolicy { true }) as Outgoing.Eligible
        assertEquals(state.source, result.source)
        assertSame(request, result.request)
        assertEquals("outgoing-exact\n  text", result.text)
        // This core creates no digest or transport approval. The owner must bind/review these bytes.
    }

}
