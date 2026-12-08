<?php
/**
 * Plugin Name: Shop Chat
 * Description: Gắn trợ lý AI (khung chat) vào website. Chỉ cần nhập địa chỉ máy chủ chat và mã shop.
 * Version: 1.0.0
 * Requires PHP: 7.4
 * License: GPLv2 or later
 * Text Domain: shopchat
 */

if (!defined('ABSPATH')) {
    exit;
}

const SHOPCHAT_OPTION = 'shopchat_settings';

/** Saved settings with defaults. */
function shopchat_options(): array
{
    $o = get_option(SHOPCHAT_OPTION, []);
    $o = is_array($o) ? $o : [];
    return [
        'server'  => isset($o['server']) ? (string) $o['server'] : '',
        'shop'    => isset($o['shop']) && $o['shop'] !== '' ? (string) $o['shop'] : 'default',
        'enabled' => !array_key_exists('enabled', $o) || !empty($o['enabled']),
    ];
}

/** Clean what the admin typed: a bare origin like https://chat.example.com, and a shop key in the chat system's format. */
function shopchat_sanitize($in): array
{
    $in = is_array($in) ? $in : [];
    $server = rtrim(esc_url_raw(trim((string) ($in['server'] ?? ''))), '/');
    if ($server !== '' && !preg_match('#^https?://[^/\s?\#]+$#i', $server)) {
        add_settings_error(SHOPCHAT_OPTION, 'shopchat_server', 'Địa chỉ máy chủ chỉ gồm https://tenmien, không có đường dẫn phía sau.');
        $server = '';
    }
    $shop = strtolower(trim((string) ($in['shop'] ?? '')));
    if ($shop === '') {
        $shop = 'default';
    } elseif (!preg_match('/^(default|[a-z0-9][a-z0-9-]{1,38})$/', $shop)) {
        add_settings_error(SHOPCHAT_OPTION, 'shopchat_shop', 'Mã shop gồm chữ thường, số và dấu gạch ngang (2-39 ký tự).');
        $shop = 'default';
    }
    return ['server' => $server, 'shop' => $shop, 'enabled' => !empty($in['enabled'])];
}

/** The one line that puts the chat on the site. Empty string = do nothing. */
function shopchat_script_tag(array $o): string
{
    if ($o['server'] === '' || !$o['enabled']) {
        return '';
    }
    // data-cfasync / data-no-* keep common optimisation plugins from deferring or merging it (the widget needs document.currentScript)
    return sprintf(
        '<script src="%s" data-shop="%s" data-cfasync="false" data-no-optimize="1" data-no-defer="1" data-no-minify="1"></script>' . "\n",
        esc_url($o['server'] . '/widget.js'),
        esc_attr($o['shop'])
    );
}

add_action('wp_footer', function () {
    if (is_admin() || (function_exists('is_customize_preview') && is_customize_preview())) {
        return;
    }
    echo shopchat_script_tag(shopchat_options()); // phpcs:ignore WordPress.Security.EscapeOutput -- escaped inside
}, 99);

add_action('admin_menu', function () {
    add_options_page('Shop Chat', 'Shop Chat', 'manage_options', 'shopchat', 'shopchat_settings_page');
});

add_action('admin_init', function () {
    register_setting('shopchat', SHOPCHAT_OPTION, ['type' => 'array', 'sanitize_callback' => 'shopchat_sanitize', 'default' => []]);
});

add_filter('plugin_action_links_' . plugin_basename(__FILE__), function ($links) {
    array_unshift($links, '<a href="' . esc_url(admin_url('options-general.php?page=shopchat')) . '">Cài đặt</a>');
    return $links;
});

function shopchat_settings_page(): void
{
    if (!current_user_can('manage_options')) {
        return;
    }
    $o = shopchat_options();
    ?>
    <div class="wrap">
        <h1>Shop Chat</h1>
        <p>Gắn trợ lý AI vào website. Địa chỉ máy chủ và mã shop do nhà cung cấp dịch vụ gửi cho bạn.</p>
        <form method="post" action="options.php">
            <?php settings_fields('shopchat'); ?>
            <table class="form-table" role="presentation">
                <tr>
                    <th scope="row"><label for="shopchat_server">Địa chỉ máy chủ chat</label></th>
                    <td>
                        <input id="shopchat_server" class="regular-text" type="url" name="<?php echo esc_attr(SHOPCHAT_OPTION); ?>[server]"
                               value="<?php echo esc_attr($o['server']); ?>" placeholder="https://chat.tenmiencuaban.vn">
                        <p class="description">Ví dụ https://chat.tenmiencuaban.vn (không có dấu / và đường dẫn ở cuối).</p>
                    </td>
                </tr>
                <tr>
                    <th scope="row"><label for="shopchat_shop">Mã shop</label></th>
                    <td>
                        <input id="shopchat_shop" class="regular-text" type="text" name="<?php echo esc_attr(SHOPCHAT_OPTION); ?>[shop]"
                               value="<?php echo esc_attr($o['shop']); ?>" placeholder="ten-shop" autocapitalize="none">
                        <p class="description">Chữ thường, số và dấu gạch ngang. Để trống nếu chỉ có một shop.</p>
                    </td>
                </tr>
                <tr>
                    <th scope="row">Hiển thị</th>
                    <td>
                        <label>
                            <input type="checkbox" name="<?php echo esc_attr(SHOPCHAT_OPTION); ?>[enabled]" value="1" <?php checked($o['enabled']); ?>>
                            Hiện khung chat trên website
                        </label>
                    </td>
                </tr>
            </table>
            <?php submit_button('Lưu'); ?>
        </form>
        <?php if (shopchat_script_tag($o) !== '') : ?>
            <h2>Đoạn mã đang được gắn vào cuối mỗi trang</h2>
            <pre style="background:#fff;border:1px solid #ccd0d4;padding:12px;overflow:auto"><?php echo esc_html(trim(shopchat_script_tag($o))); ?></pre>
            <p class="description">Website của bạn phải có trong danh sách website được phép của shop (nhà cung cấp dịch vụ cài đặt). Nếu khung chat không hiện, hãy báo họ địa chỉ <code><?php echo esc_html(home_url()); ?></code>.</p>
        <?php endif; ?>
    </div>
    <?php
}

register_uninstall_hook(__FILE__, 'shopchat_uninstall');

function shopchat_uninstall(): void
{
    delete_option(SHOPCHAT_OPTION);
}
