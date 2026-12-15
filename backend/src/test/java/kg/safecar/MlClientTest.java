package kg.safecar;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

class MlClientTest {

    @Test
    void removesTrailingSlashes() {
        assertEquals("https://x.hf.space", MlClient.removeTrailingSlashes("https://x.hf.space/"));
        assertEquals("https://x.hf.space", MlClient.removeTrailingSlashes("https://x.hf.space//"));
        assertEquals("http://localhost:8000", MlClient.removeTrailingSlashes("http://localhost:8000"));
        assertEquals("http://localhost:8000", MlClient.removeTrailingSlashes(" http://localhost:8000/ "));
    }
}
