WEB_DIRECTORY = "./web"


async def comfy_entrypoint():
    from comfy_api.latest import ComfyExtension
    from server import PromptServer

    from .art_nodes import NODES
    from .preview import register_preview
    from .color_nodes import register_color_routes

    class LoulanArtisticWords(ComfyExtension):
        async def get_node_list(self):
            return NODES

    register_preview(PromptServer.instance.routes)
    register_color_routes(PromptServer.instance.routes)
    return LoulanArtisticWords()
