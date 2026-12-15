package kg.safecar;

import java.util.List;

import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

/**
 * Работа с таблицей photos: (id, listing_id, phash).
 */
@Repository
public class PhotoRepository {

    /** Одна строка таблицы photos. */
    public record Photo(String listingId, String phash) {
    }

    private final JdbcTemplate jdbc;

    public PhotoRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public void save(String listingId, String phash) {
        // "?" защищает от SQL-инъекций: значения передаются отдельно от текста запроса
        jdbc.update("INSERT INTO photos (listing_id, phash) VALUES (?, ?)", listingId, phash);
    }

    public List<Photo> findAll() {
        return jdbc.query("SELECT listing_id, phash FROM photos",
                (row, rowNum) -> new Photo(row.getString("listing_id"), row.getString("phash")));
    }
}
