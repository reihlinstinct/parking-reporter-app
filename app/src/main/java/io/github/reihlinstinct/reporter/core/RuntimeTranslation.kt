package io.github.reihlinstinct.reporter.core

/** Pure immutable translation freshness/purpose seam. No engine, storage, UI or transport. */
object RuntimeTranslation {
    enum class Purpose { CATEGORY_DISPLAY, DESCRIPTION_DISPLAY, SUBMISSION }
    enum class Status { IDLE, PENDING, READY, UNAVAILABLE, ERROR, INVALID_RESULT }
    enum class Refusal { UNKNOWN_LANGUAGE, UNSUPPORTED_LANGUAGE, NO_SUBMISSION_RESULT, UNQUALIFIED_RESULT, EMPTY_SOURCE }

    /** The owner supplies actual-language provenance, never inferred from the UI locale here. */
    data class Source(
        val reportId: String,
        val revision: Long,
        val text: String,
        val actualLanguage: String?,
        val displayLanguage: String,
        val categoryCode: String,
        val categoryName: String,
        val categoryPath: List<String>,
        val factsRevision: Long,
        val templateRevision: String,
        val engineVersion: String,
    ) {
        init { require(reportId.isNotBlank() && revision >= 0 && engineVersion.isNotBlank()) }
        internal fun snapshot() = copy(categoryPath = java.util.Collections.unmodifiableList(ArrayList(categoryPath)))
    }

    /** Token identity is issued by this lifecycle. Completions cannot invent another source/purpose. */
    class Request internal constructor(
        val sequence: Long,
        val purpose: Purpose,
        val targetLanguage: String,
        val source: Source,
    )
    sealed interface Completion {
        data class Success(val text: String, val language: String, val engineVersion: String) : Completion
        object Unavailable : Completion
        object Error : Completion
    }
    class Accepted internal constructor(val request: Request, val text: String)

    /** An app-owned reviewed policy, NOT a flag returned by the translation engine. */
    fun interface QualificationPolicy { fun permits(request: Request): Boolean }

    /** Catalog-resolved codes supplied by the caller. This core names no language constants. */
    class LanguagePolicy(passthrough: Set<String>, reverseSources: Set<String>, val submissionTarget: String) {
        val passthrough: Set<String> = java.util.Collections.unmodifiableSet(HashSet(passthrough))
        val reverseSources: Set<String> = java.util.Collections.unmodifiableSet(HashSet(reverseSources))
        init {
            require(submissionTarget.isNotBlank())
            require(this.passthrough.none { it.isBlank() } && this.reverseSources.none { it.isBlank() })
            require(this.passthrough.intersect(this.reverseSources).isEmpty())
        }
    }
    sealed interface Outgoing {
        /** Translation eligibility only. Caller must bind/review these exact bytes independently. */
        data class Eligible(val source: Source, val text: String, val transformed: Boolean, val request: Request?) : Outgoing
        data class Blocked(val reason: Refusal) : Outgoing
    }

    class State private constructor(
        val source: Source,
        private val nextSequence: Long,
        val pending: Request?,
        val accepted: Accepted?,
        val status: Status,
    ) {
        companion object {
            fun initial(source: Source) = State(source.snapshot(), 1, null, null, Status.IDLE)
        }
        /** Caller increments revision for EVERY effective dependency change, even A -> B -> A. */
        fun change(next: Source): State {
            require(next.reportId == source.reportId) { "Create a fresh lifecycle for another report" }
            require(next.revision > source.revision) { "Source revisions must increase" }
            return State(next.snapshot(), nextSequence, null, null, Status.IDLE)
        }
        fun request(purpose: Purpose, targetLanguage: String): State {
            require(targetLanguage.isNotBlank())
            check(nextSequence < Long.MAX_VALUE) { "Request sequence exhausted" }
            val request = Request(nextSequence, purpose, targetLanguage, source)
            return State(source, nextSequence + 1, request, null, Status.PENDING)
        }
        /** The returned state must be reduced on the owner's serialized state-update path. */
        fun complete(request: Request, completion: Completion): State {
            // Equality alone would permit a token from a separate identical lifecycle.
            if (pending !== request || request.source != source) return this
            return when (completion) {
                Completion.Unavailable -> State(source, nextSequence, null, null, Status.UNAVAILABLE)
                Completion.Error -> State(source, nextSequence, null, null, Status.ERROR)
                is Completion.Success -> if (completion.text.isBlank() || completion.language != request.targetLanguage ||
                    completion.engineVersion != request.source.engineVersion) {
                    State(source, nextSequence, null, null, Status.INVALID_RESULT)
                } else State(source, nextSequence, null, Accepted(request, completion.text), Status.READY)
            }
        }
        /** Reevaluate reviewed qualification at use time; engine output never grants it. */
        fun outgoing(languages: LanguagePolicy, qualification: QualificationPolicy): Outgoing {
            if (source.text.isBlank()) return Outgoing.Blocked(Refusal.EMPTY_SOURCE)
            val language = source.actualLanguage ?: return Outgoing.Blocked(Refusal.UNKNOWN_LANGUAGE)
            if (language in languages.passthrough) return Outgoing.Eligible(source, source.text, false, null)
            if (language !in languages.reverseSources) return Outgoing.Blocked(Refusal.UNSUPPORTED_LANGUAGE)
            val result = accepted ?: return Outgoing.Blocked(Refusal.NO_SUBMISSION_RESULT)
            val request = result.request
            if (request.purpose != Purpose.SUBMISSION || request.targetLanguage != languages.submissionTarget || request.source != source)
                return Outgoing.Blocked(Refusal.NO_SUBMISSION_RESULT)
            if (!qualification.permits(request)) return Outgoing.Blocked(Refusal.UNQUALIFIED_RESULT)
            return Outgoing.Eligible(source, result.text, true, request)
        }
    }
}
