/*
 Template Name: Zegva - Responsive Bootstrap 4 Admin Dashboard
 Author: Themesdesign
 Website: www.themesdesign.in
 File: Datatable js
 */

$(document).ready(function() {
    $('#datatable').DataTable({
        language: {
            search: "搜索：",
            searchPlaceholder: "搜索游戏名称…",
            lengthMenu: "每页显示 _MENU_ 条",
            info: "显示第 _START_ 到 _END_ 条，共 _TOTAL_ 条",
            infoEmpty: "暂无数据",
            infoFiltered: "（从 _MAX_ 条记录中筛选）",
            zeroRecords: "没有找到匹配的记录",
            emptyTable: "暂无数据",
            paginate: {
                previous: "上一页",
                next: "下一页"
            }
        }
    });

    //Buttons examples
    var table = $('#datatable-buttons').DataTable({
        lengthChange: false,
        buttons: ['copy', 'excel', 'pdf', 'colvis']
    });

    table.buttons().container()
        .appendTo('#datatable-buttons_wrapper .col-md-6:eq(0)');
} );



