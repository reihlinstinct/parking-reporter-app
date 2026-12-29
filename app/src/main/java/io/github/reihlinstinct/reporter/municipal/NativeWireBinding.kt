package io.github.reihlinstinct.reporter.municipal

/** New inactive protocol commitment, NOT proof of human approval and NOT ReviewDraft.digest.
 * Existing PythonJson wire bytes are reused. Dynamic session Token and returned contact ID
 * are replaced by domain-specific sentinels. The caller must present/review this frozen snapshot
 * through a future UI integration. Nothing constructs a production sender here.
 */
object NativeWireBinding {
    private fun contact(payload: NativeMunicipalReceiptPort.Payload): LinkedHashMap<String, Any?> {
        val result=LinkedHashMap(payload.contact)
        result["Token"]="<native-wire-v1-session>"
        return result
    }
    fun digest(payload: NativeMunicipalReceiptPort.Payload): String {
        require(!payload.report.containsKey("Token") && !payload.report.containsKey("contact"))
        val contact=contact(payload)
        val upsert=LinkedHashMap(contact).also { it["SignUpByApp"]=true }
        val createdContact=LinkedHashMap(contact).also { it["ContactIdInCRM"]="<native-wire-v1-contact-id>" }
        val create=LinkedHashMap(payload.report).also {
            it["Token"]="<native-wire-v1-session>"; it["contact"]=createdContact
        }
        val bytes=java.io.ByteArrayOutputStream()
        java.io.DataOutputStream(bytes).use { out ->
            for (value in listOf("native-reviewed-wire-v1".toByteArray(Charsets.UTF_8),
                PythonJson.writeBytes(upsert),PythonJson.writeBytes(create))) {
                out.writeInt(value.size);out.write(value)
            }
        }
        return java.security.MessageDigest.getInstance("SHA-256").digest(bytes.toByteArray())
            .joinToString("") { "%02x".format(it) }
    }
}
